"""원문 → 추출 → 드림 → 검색 전체 흐름 (가짜 모델)."""

import dataclasses

import pytest
from sqlalchemy.exc import StatementError

from folio_memory_server.extract import service as extract
from folio_memory_server.ingest import episodes
from folio_memory_server.pages import dream
from folio_memory_server.providers.base import Usage
from folio_memory_server.providers.llm.schemas import ExtractedNote, Extraction
from folio_memory_server.search import service as search
from folio_memory_server.worker import runner as worker

# 줄 하나(u0)에서 사실 셋이 나왔을 때 남아야 하는 노트: (칸, 중복 방지 키, 본문, 근거 줄)
THREE_NOTES = [
    ("personal", "note:s1:u0", "포트는 8080", ["u0"]),
    ("personal", "note:s1:u0:1", "DB는 Postgres 17", ["u0"]),
    ("personal", "note:s1:u0:2", "배포는 도커 컴포즈", ["u0"]),
]


def lines(*texts, start=0):
    return [{"uuid": f"u{start + i}", "role": "user" if i % 2 == 0 else "assistant", "text": t} for i, t in enumerate(texts)]


def q(app, query, profile="personal", **kw):
    return search.search(app, account="acct", profiles=[profile], include_shared=False, query=query, **kw)["results"]


def answer(*notes):
    """추출 모델의 답 한 번. notes는 (본문, [근거 줄 uuid])."""
    return Extraction(notes=[ExtractedNote(body=b, line_uuids=u) for b, u in notes]), Usage("fake", "fake-extract", "extract")


def saved(app):
    """저장된 노트를 쓴 순서대로: (칸, 중복 방지 키, 본문, 근거 줄)."""
    with app.db.raw_tx() as conn:
        rows = conn.execute("select profile, idempotency_key, body, source_line_uuids from memory_episodes order by id").fetchall()
    return [(r["profile"], r["idempotency_key"], r["body"], r["source_line_uuids"]) for r in rows]


def count(app, table, where="true"):
    with app.db.raw_tx() as conn:
        return conn.execute(f"select count(*) as n from {table} where {where}").fetchone()["n"]


def progress(app):
    """세션마다 추출이 어느 줄(id)까지 갔는지."""
    with app.db.raw_tx() as conn:
        return [r["through_line_id"] for r in conn.execute("select through_line_id from memory_session_extracts").fetchall()]


def with_budget(app, chars):
    """추출 한 번에 모델에 주는 글자 예산만 바꾼 실행 묶음."""
    return dataclasses.replace(app, settings=app.settings.model_copy(update={"extract_input_chars": chars}))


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

    # 확신이 없어 보류한 노트는 하루 뒤에 다시 읽는다. 그 전의 드림은 읽지 않는다
    assert dream.run(app, "acct", "personal")["notes_read"] == 0
    with app.db.raw_tx() as conn:
        conn.execute("update memory_episode_marks set marked_at = now() - interval '2 days' where outcome='held'")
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

    def one_note_cites_a_missing_line(group, repo, today, **_):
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


def _three_facts_in_one_line(client, app, admin_h, monkeypatch):
    """세션 s1의 줄 하나(u0)에서 추출 모델이 사실 셋을 뽑는다."""
    client.post(
        "/api/sessions/s1/lines", headers=admin_h, json={"lines": lines("포트는 8080, DB는 Postgres 17, 배포는 도커 컴포즈로 정했다")}
    )
    said = answer(("포트는 8080", ["u0"]), ("DB는 Postgres 17", ["u0"]), ("배포는 도커 컴포즈", ["u0"]))
    monkeypatch.setattr(app.llm, "extract", lambda *a, **_: said)


def test_every_fact_from_one_line_becomes_a_note(client, app, admin_h, monkeypatch):
    """한 줄에서 사실 셋이 나오면 노트도 셋이다. 첫째의 키는 예전 그대로이고 둘째부터 순번이 붙는다."""
    _three_facts_in_one_line(client, app, admin_h, monkeypatch)
    r = extract.run(app, "acct", "s1")
    assert (r["notes"], r["skipped"]) == (3, 0)
    assert saved(app) == THREE_NOTES
    assert count(app, "memory_chunks") == 3  # 노트마다 색인 조각이 있어야 검색에 나온다


def test_extracting_the_same_lines_again_adds_no_note(client, app, admin_h, monkeypatch):
    _three_facts_in_one_line(client, app, admin_h, monkeypatch)
    extract.run(app, "acct", "s1")
    assert extract.run(app, "acct", "s1")["notes"] == 0  # 진행 위치 기억
    with app.db.raw_tx() as conn:  # 진행 위치를 잃어 같은 줄을 다시 뽑아도 늘지 않는다
        conn.execute("delete from memory_session_extracts")
    r = extract.run(app, "acct", "s1")
    assert (r["notes"], r["skipped"]) == (0, 3)
    assert saved(app) == THREE_NOTES


def test_note_saved_under_the_old_key_is_not_saved_twice(client, app, admin_h, monkeypatch):
    """예전 서버는 한 줄에서 노트 하나만 남겼다. 그 세션을 다시 뽑으면 남아 있던 노트는 그대로 두고 빠졌던 것만 더한다."""
    _three_facts_in_one_line(client, app, admin_h, monkeypatch)
    episodes.add_episode(
        app,
        account="acct",
        profile="personal",
        kind="note",
        body="포트는 8080",
        idempotency_key="note:s1:u0",
        session_id="s1",
        line_uuids=["u0"],
    )
    r = extract.run(app, "acct", "s1")
    assert (r["notes"], r["skipped"]) == (2, 1)
    assert saved(app) == THREE_NOTES


def test_note_repeated_word_for_word_is_saved_once(client, app, admin_h, monkeypatch):
    """모델이 글이 같은 노트를 되풀이하면 하나만 남긴다. 버린 것은 순번을 쓰지 않는다."""
    client.post(
        "/api/sessions/s1/lines",
        headers=admin_h,
        json={"lines": lines("포트는 8080, DB는 Postgres 17로 정했다", "다시 말하지만 포트는 8080이다")},
    )
    said = answer(("포트는 8080", ["u0"]), ("포트는 8080", ["u0"]), ("포트는 8080", ["u1"]), ("DB는 Postgres 17", ["u0"]))
    monkeypatch.setattr(app.llm, "extract", lambda *a, **_: said)
    r = extract.run(app, "acct", "s1")
    assert (r["notes"], r["skipped"]) == (2, 0)
    assert saved(app) == [("personal", "note:s1:u0", "포트는 8080", ["u0"]), ("personal", "note:s1:u0:1", "DB는 Postgres 17", ["u0"])]


def test_embedding_failure_saves_no_note_and_no_progress(client, app, admin_h, monkeypatch):
    """묶음의 임베딩이 실패하면 노트도 진행 위치도 남지 않는다. 그래서 다시 뽑은 답이 사실을 다른 줄에 묶어도 한 벌만 남는다."""
    client.post(
        "/api/sessions/s1/lines",
        headers=admin_h,
        json={"lines": lines("배포는 도커 컴포즈로 한다고 정했다", "그래서 서버 한 대에 올린다", "DB 백업은 매일 새벽 3시에 돌린다")},
    )
    replies = iter(
        [
            answer(("배포: 도커 컴포즈, 서버 한 대", ["u0", "u1"]), ("백업: 매일 03시", ["u2"])),
            answer(("서버 한 대에 도커 컴포즈로 배포", ["u1"]), ("백업: 매일 03시", ["u2"])),  # 다시 물으면 같은 사실을 다른 줄에 묶는다
        ]
    )
    monkeypatch.setattr(app.llm, "extract", lambda *a, **_: next(replies))
    real = app.embedder.embed

    def down(texts, input_type):  # 둘째 노트에서 검색용 AI가 잠깐 멈춘다
        if any("백업" in t for t in texts):
            raise RuntimeError("embedder down")
        return real(texts, input_type)

    monkeypatch.setattr(app.embedder, "embed", down)
    with pytest.raises(RuntimeError, match="embedder down"):
        extract.run(app, "acct", "s1")
    assert (saved(app), count(app, "memory_chunks"), count(app, "memory_session_extracts")) == ([], 0, 0)
    assert count(app, "memory_usage", "purpose = 'extract'") == 1  # 모델을 부른 값은 이미 나갔으므로 사용량에는 남는다

    monkeypatch.setattr(app.embedder, "embed", real)
    r = extract.run(app, "acct", "s1")
    assert (r["notes"], r["skipped"]) == (2, 0)
    assert saved(app) == [
        ("personal", "note:s1:u1", "서버 한 대에 도커 컴포즈로 배포", ["u1"]),
        ("personal", "note:s1:u2", "백업: 매일 03시", ["u2"]),
    ]


def test_batch_with_two_profiles_is_written_all_or_nothing(client, app, admin_h, monkeypatch):
    """한 묶음에 칸이 섞여 있어도 기록은 한 트랜잭션이다. 뒤 칸의 노트를 못 쓰면 앞 칸의 노트와 진행 위치도 남지 않는다."""
    client.post("/api/sessions/s1/lines", headers=admin_h, json={"lines": lines("포트는 8080으로 정했다 확실히")})
    client.post(
        "/api/sessions/s1/lines", headers=admin_h, json={"profile": "work", "lines": lines("회사 배포는 금요일에 하지 않는다", start=1)}
    )
    real = app.embedder.embed

    def short(texts, input_type):  # work 칸 노트의 벡터가 짧게 와서 DB가 조각을 받지 않는다
        vecs, usage = real(texts, input_type)
        return [v[:3] if "금요일" in t else v for t, v in zip(texts, vecs, strict=True)], usage

    monkeypatch.setattr(app.embedder, "embed", short)
    with pytest.raises(StatementError, match="expected 1024 dimensions"):
        extract.run(app, "acct", "s1")
    assert (saved(app), count(app, "memory_chunks"), count(app, "memory_session_extracts")) == ([], 0, 0)

    monkeypatch.setattr(app.embedder, "embed", real)
    r = extract.run(app, "acct", "s1")
    assert (r["notes"], r["skipped"], r["profiles"]) == (2, 0, ["personal", "work"])
    assert saved(app) == [
        ("personal", "note:s1:u0", "포트는 8080으로 정했다 확실히", ["u0"]),
        ("work", "note:s1:u1", "회사 배포는 금요일에 하지 않는다", ["u1"]),
    ]


def test_extract_gives_the_model_no_more_than_the_budget_at_once(client, app, admin_h, monkeypatch):
    """세션이 길어도 한 번에 글자 예산까지만 모델에 준다. 모든 줄이 한 번씩 가고 진행 위치는 끝 줄에 선다."""
    client.post("/api/sessions/s1/lines", headers=admin_h, json={"lines": lines(*["가" * 4000] * 40)})
    asked, chars = [], []

    def model(ls, repo, today, **_):
        asked.append([ln["line_uuid"] for ln in ls])
        chars.append(sum(len(ln["text"]) for ln in ls))
        return answer()

    monkeypatch.setattr(app.llm, "extract", model)
    extract.run(with_budget(app, 20000), "acct", "s1")
    assert chars == [16000] * 10  # 4,000자 줄 넷씩. 다섯이면 줄 머리까지 20,000자를 넘는다
    assert [u for uuids in asked for u in uuids] == [f"u{i}" for i in range(40)]
    assert progress(app) == [40]


def test_line_longer_than_the_budget_goes_alone(client, app, admin_h, monkeypatch):
    client.post("/api/sessions/s1/lines", headers=admin_h, json={"lines": lines(*["가" * 4000] * 3)})
    asked = []

    def model(ls, repo, today, **_):
        asked.append([ln["line_uuid"] for ln in ls])
        return answer()

    monkeypatch.setattr(app.llm, "extract", model)
    extract.run(with_budget(app, 2000), "acct", "s1")
    assert asked == [["u0"], ["u1"], ["u2"]]
    assert progress(app) == [3]


def test_failed_batch_keeps_the_batches_before_it(client, app, admin_h, monkeypatch):
    """묶음마다 노트와 진행 위치를 함께 남긴다. 셋째 묶음에서 모델이 실패해도 앞 두 묶음은 남고, 다시 돌리면 셋째부터 잇는다."""
    client.post("/api/sessions/s1/lines", headers=admin_h, json={"lines": lines(*["가" * 4000] * 6)})
    asked, down = [], [True]

    def model(ls, repo, today, **_):
        uuids = [ln["line_uuid"] for ln in ls]
        asked.append(uuids)
        if down and "u4" in uuids:
            raise RuntimeError("model down")
        return answer(*[(f"{u}에서 정한 것", [u]) for u in uuids])

    monkeypatch.setattr(app.llm, "extract", model)
    small = with_budget(app, 10000)  # 4,000자 줄 둘씩 한 묶음
    with pytest.raises(RuntimeError, match="model down"):
        extract.run(small, "acct", "s1")
    assert asked == [["u0", "u1"], ["u2", "u3"], ["u4", "u5"]]
    assert [body for _, _, body, _ in saved(app)] == ["u0에서 정한 것", "u1에서 정한 것", "u2에서 정한 것", "u3에서 정한 것"]
    assert progress(app) == [4]

    down.clear()
    r = extract.run(small, "acct", "s1")
    assert asked[3:] == [["u4", "u5"]]  # 앞 두 묶음은 다시 묻지 않는다
    assert (r["notes"], r["skipped"]) == (2, 0)
    assert [body for _, _, body, _ in saved(app)][4:] == ["u4에서 정한 것", "u5에서 정한 것"]
    assert progress(app) == [6]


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


def talk(client, admin_h, *texts, start=0, session="s1", **body):
    r = client.post(f"/api/sessions/{session}/lines", headers=admin_h, json={"lines": lines(*texts, start=start), **body})
    assert r.status_code == 200, r.text


def due_in(app, kind="extract"):
    """대기 중인 작업마다 몇 초 뒤에 도는지."""
    with app.db.raw_tx() as conn:
        rows = conn.execute(
            "select extract(epoch from run_after - now())::float as s from memory_jobs where kind = %s and status = 'queued'", (kind,)
        ).fetchall()
    return [max(0, round(r["s"], -1)) for r in rows]


@pytest.fixture
def waiting(client, app):
    """시험용 0초 대신 진짜 기다리는 시간으로 도는 서버."""
    from folio_memory_server.shared import state

    given = {"extract_quiet_seconds": 300, "extract_every_turns": 5, "dream_delay_seconds": 300, "dream_notes_delay_seconds": 1800}
    state.STATE["app"] = dataclasses.replace(app, settings=app.settings.model_copy(update=given))
    return state.STATE["app"]


def test_extracts_every_five_turns_or_after_quiet(client, waiting, admin_h):
    for i in range(4):
        talk(client, admin_h, "질문", "답변", start=2 * i)
        assert due_in(waiting) == [300]
    talk(client, admin_h, "질문", "답변", start=8)
    assert due_in(waiting) == [0]  # 다섯 번째에 앞당긴다
    assert worker.drain(waiting)[0]["kind"] == "extract"
    talk(client, admin_h, "질문", "답변", start=10)
    assert due_in(waiting) == [300]  # 뽑은 뒤에는 처음부터 다시 센다


def test_long_talk_is_extracted_before_five_turns(client, waiting, admin_h):
    talk(client, admin_h, "질문", *["가" * 8000] * 5)
    assert due_in(waiting) == [0]


def test_zero_turns_waits_for_quiet_only(client, waiting, admin_h):
    from folio_memory_server.shared import state

    state.STATE["app"] = dataclasses.replace(waiting, settings=waiting.settings.model_copy(update={"extract_every_turns": 0}))
    talk(client, admin_h, *["가" * 8000] * 20)
    assert due_in(waiting) == [300]


def test_flush_extracts_what_is_left_right_away(client, waiting, admin_h):
    talk(client, admin_h, "질문", "답변")
    talk(client, admin_h, flush=True)  # 끝날 때는 올릴 줄이 없을 때가 많다
    assert due_in(waiting) == [0]
    worker.drain(waiting)
    talk(client, admin_h, flush=True)  # 남은 것이 없으면 작업도 없다
    assert due_in(waiting) == []


def test_more_talk_does_not_hurry_a_failed_job(client, waiting, admin_h):
    talk(client, admin_h, *["말"] * 10)
    with waiting.db.raw_tx() as conn:
        conn.execute("update memory_jobs set attempts = 1, run_after = now() + interval '10 minutes'")
    talk(client, admin_h, "말", start=10)
    assert due_in(waiting) == [600]


def test_running_job_takes_the_new_lines(client, waiting, admin_h):
    """뽑는 중에 온 줄은 그 작업이 가져가므로, 한 줄짜리 추출을 바로 또 걸지 않는다."""
    talk(client, admin_h, *["말"] * 10)
    with waiting.db.raw_tx() as conn:
        conn.execute("update memory_jobs set status = 'running'")
    talk(client, admin_h, "말", "말", start=10)
    assert due_in(waiting) == [300]


def test_agreement_is_read_with_the_proposal_before_it(client, app, admin_h, monkeypatch):
    """제안과 "ㅇㅇ" 사이에서 묶음이 끊겨도 모델은 제안을 보고, 노트의 근거에 두 줄이 남는다."""
    talk(client, admin_h, "포트를 뭘로 할까", "8080으로 할까요?")
    monkeypatch.setattr(app.llm, "extract", lambda *a, **_: answer(("DB는 Postgres 17", ["u0"])))
    extract.run(app, "acct", "s1")
    seen = []

    def model(ls, repo, today, context, known):
        seen.append(([x["line_uuid"] for x in ls], [x["text"] for x in context], known))
        return answer(("포트는 8080", ["u1", "u2"]), ("지나간 이야기", ["u0"]))

    monkeypatch.setattr(app.llm, "extract", model)
    talk(client, admin_h, "ㅇㅇ", start=2)
    r = extract.run(app, "acct", "s1")
    assert seen == [(["u2"], ["포트를 뭘로 할까", "8080으로 할까요?"], ["DB는 Postgres 17"])]
    assert saved(app)[1:] == [("personal", "note:s1:u2", "포트는 8080", ["u1", "u2"])]
    assert r["skipped"] == 1  # 새 줄에 근거가 없는 노트


@pytest.mark.parametrize(
    "said, cited, origin",
    [
        (True, ["u0"], "user"),
        (True, ["u1", "u0"], "user"),  # 제안과 받아들인 말이 함께 근거다
        (False, ["u0"], "inferred"),  # 사용자 줄에서 모델이 짐작했다
        (True, ["u1"], "inferred"),  # 모델이 직접 말했다고 해도 근거가 AI의 답뿐이다
        (True, ["u2"], "automation"),
        (True, ["u2", "u1"], "automation"),
        (True, ["u0", "u2"], "user"),
    ],
)
def test_note_keeps_who_said_it(client, app, admin_h, monkeypatch, said, cited, origin):
    talk(client, admin_h, "보고는 표로 해 줘", "표로 할까요?")
    order = {"uuid": "u2", "role": "automation", "text": "표로 보고한다"}
    client.post("/api/sessions/s1/lines", headers=admin_h, json={"lines": [order]})
    note = ExtractedNote(body="보고는 표로 한다", line_uuids=cited, said_by_user=said)
    monkeypatch.setattr(app.llm, "extract", lambda *a, **_: (Extraction(notes=[note]), Usage("fake", "fake-extract", "extract")))
    extract.run(app, "acct", "s1")
    with app.db.raw_tx() as conn:
        assert [r["origin"] for r in conn.execute("select origin from memory_episodes").fetchall()] == [origin]


@pytest.mark.parametrize("said, hour", [(True, 15), (False, 9)])
def test_the_users_words_carry_the_time_they_were_said(client, app, admin_h, monkeypatch, said, hour):
    """9시의 제안을 15시에 고쳐 줬으면 15시의 말이다. 그사이 다른 곳에서 고친 말보다 나중이어야 한다."""
    talk = [("u0", "assistant", 9), ("u1", "user", 12), ("u2", "user", 15), ("u3", "assistant", 16)]
    sent = [{"uuid": u, "role": role, "text": "보고 이야기", "ts": f"2026-12-30T{h:02d}:00:00Z"} for u, role, h in talk]
    client.post("/api/sessions/s1/lines", headers=admin_h, json={"lines": sent})
    note = ExtractedNote(body="보고는 글로 한다", line_uuids=["u0", "u1", "u2", "u3"], said_by_user=said)
    monkeypatch.setattr(app.llm, "extract", lambda *a, **_: (Extraction(notes=[note]), Usage("fake", "fake-extract", "extract")))
    extract.run(app, "acct", "s1")
    with app.db.raw_tx() as conn:
        got = conn.execute("select extract(hour from occurred_at at time zone 'UTC') as h, idempotency_key from memory_episodes").fetchone()
    assert (got["h"], got["idempotency_key"]) == (hour, "note:s1:u0")


def test_old_proposal_alone_does_not_make_a_note_the_users_words(client, app, admin_h, monkeypatch):
    """앞선 대화의 사용자 줄은 이미 센 말이다. 새 줄이 AI의 답뿐이면 직접 말한 것이 아니다."""
    talk(client, admin_h, "보고를 어떻게 할까")
    monkeypatch.setattr(app.llm, "extract", lambda *a, **_: answer())
    extract.run(app, "acct", "s1")
    note = ExtractedNote(body="보고는 표로 한다", line_uuids=["u0", "a1"], said_by_user=True)
    monkeypatch.setattr(app.llm, "extract", lambda *a, **_: (Extraction(notes=[note]), Usage("fake", "fake-extract", "extract")))
    reply = {"uuid": "a1", "role": "assistant", "text": "표로 하겠습니다"}
    client.post("/api/sessions/s1/lines", headers=admin_h, json={"lines": [reply]})
    extract.run(app, "acct", "s1")
    with app.db.raw_tx() as conn:
        assert [r["origin"] for r in conn.execute("select origin from memory_episodes").fetchall()] == ["inferred"]


def test_context_stays_inside_its_profile_and_skips_redacted_lines(client, app, admin_h, monkeypatch):
    talk(client, admin_h, "회사 이야기", repo="acme-api")
    talk(client, admin_h, "가려진 이야기", "개인 이야기", start=1)
    with app.db.raw_tx() as conn:
        conn.execute("set local folio.redact = 'on'")
        conn.execute("update memory_raw_lines set redacted_at = now() where line_uuid = 'u1'")
    monkeypatch.setattr(app.llm, "extract", lambda *a, **_: answer(("회사 사실", ["u0"]), ("개인 사실", ["u2"])))
    extract.run(app, "acct", "s1")
    seen = []

    def model(ls, repo, today, context, known):
        seen.append(([x["text"] for x in context], known))
        return answer()

    monkeypatch.setattr(app.llm, "extract", model)
    talk(client, admin_h, "다음 이야기", start=3)
    extract.run(app, "acct", "s1")
    assert seen == [(["개인 이야기"], ["개인 사실"])]


def test_context_leaves_room_for_small_models(client, app, admin_h, monkeypatch):
    talk(client, admin_h, *["가" * 4000] * 10)
    monkeypatch.setattr(app.llm, "extract", lambda *a, **_: answer(*[(f"{i}" + "나" * 300, ["u0"]) for i in range(9)]))
    small = with_budget(app, 8000)
    extract.run(app, "acct", "s1")
    sizes = []

    def model(ls, repo, today, context, known):
        sizes.append((len(context), len(known)))
        return answer()

    monkeypatch.setattr(app.llm, "extract", model)
    talk(client, admin_h, "새 줄", start=10)
    extract.run(small, "acct", "s1")
    assert sizes == [(1, 6)]  # 각각 2,000자까지: 1,000자로 줄인 앞줄 하나, 300자 노트 여섯


def test_dream_waits_for_notes_but_not_for_remember(client, waiting, admin_h):
    """대화 노트는 30분에 한 번 정리하고, 그사이 "기억해"가 오면 5분 뒤로 앞당긴다."""
    talk(client, admin_h, "배포는 도커 컴포즈로 하기로 확정했다", flush=True)
    worker.drain(waiting)
    assert due_in(waiting, "dream") == [1800]
    r = client.post("/api/memory/episodes", headers=admin_h, json={"body": "포트는 8080", "idempotency_key": "e1"})
    assert r.status_code == 200
    assert due_in(waiting, "dream") == [300]


def test_talk_without_notes_starts_no_dream(client, app, admin_h):
    talk(client, admin_h, "이건 어떻게 하지?")
    assert [d["kind"] for d in worker.drain(app)] == ["extract"]


def test_dream_skips_changed_page(app):
    """드림 도중 다른 곳이 페이지를 고치면 덮어쓰지 않고 held."""
    episodes.add_episode(app, account="acct", profile="personal", kind="event", body="[work/a-b] 사실 하나 입니다", idempotency_key="e1")
    dream.run(app, "acct", "personal")
    episodes.add_episode(app, account="acct", profile="personal", kind="event", body="[work/a-b] 사실 둘 입니다", idempotency_key="e2")
    orig = app.llm.dream

    def racing(profile, episodes, pages, today, briefs=None, profile_lines=None):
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


def test_note_takes_both_tags_from_its_first_line(client, app, admin_h, monkeypatch):
    """노트의 에이전트 이름과 도구는 근거 첫 줄의 것이다. 조각의 agent도 노트를 따른다."""
    said = [("laptop", "claude-code"), ("home-server", "codex")]
    for (name, tool), line in zip(said, lines("포트는 8080", "확인했습니다"), strict=True):
        h = {"X-Folio-Service-Key": "service-test-key", "X-Folio-Account": "acct", "X-Folio-Agent": name}  # allow-secret
        client.post("/api/sessions/s1/lines", headers=h, json={"agent": tool, "lines": [line]})
    found = answer(("포트는 8080", ["u1", "u0"]), ("확인을 마쳤다", ["u1"]))
    monkeypatch.setattr(app.llm, "extract", lambda *a, **_: found)
    extract.run(app, "acct", "s1")
    with app.db.raw_tx() as conn:
        notes = conn.execute("select body, agent, tool from memory_episodes order by id").fetchall()
        pieces = conn.execute("select agent from memory_chunks order by source_id").fetchall()
    assert [(n["body"], n["agent"], n["tool"]) for n in notes] == [
        ("포트는 8080", "laptop", "claude-code"),
        ("확인을 마쳤다", "home-server", "codex"),
    ]
    assert [c["agent"] for c in pieces] == ["laptop", "home-server"]
