"""저장이 제대로 되는가: 그대로 저장 · 중복 없음 · 동시 쓰기 · 가리기 · 재시작 · 백업 복원 · 점검."""

from __future__ import annotations

import json
import math
from concurrent.futures import ThreadPoolExecutor

from folio_memory import MemoryClient

CHUNK = 1200


PGOPTIONS = "PGOPTIONS=-c search_path=memory,public"  # 표가 스키마 memory에 있다


def _broken(doctor_out: str) -> list[dict]:
    """점검에 걸린 검사. 보류가 쌓인 칸(held_over_limit)은 뺀다: 저장이 어긋난 것이 아니다.

    가짜 드림은 페이지를 나누지 못한다. 앞 테스트의 1000줄을 한 페이지에 다 쓰려다 넘치는 노트를 보류로 남긴다."""
    return [c for c in json.loads(doctor_out)["checks"] if not c["ok"] and c["name"] != "held_over_limit"]


def test_exact_roundtrip(client, stack):
    bodies = {
        "unicode": "한글·日本語·emoji 🧠✅ · 수식 ∑x² · 탭\t줄바꿈\n끝",
        "long": "\n".join(f"- 문단 {i}: " + "가나다라마바사 " * 20 for i in range(100)),
        "quotes": 'it\'s "quoted" \\ backslash ; drop table x; --',
    }
    ids = {k: client.remember(v, idempotency_key=f"rt:{k}", repo="it-repo")["id"] for k, v in bodies.items()}
    import pytest

    from folio_memory import FolioMemoryError

    with pytest.raises(FolioMemoryError) as e:
        client.remember("x" * 20001, idempotency_key="rt:too-long")
    assert e.value.status == 422 and len(str(e.value)) < 700
    for k, v in bodies.items():
        stored = stack.sql(f"select encode(convert_to(body,'UTF8'),'base64') from memory_episodes where id={ids[k]}")
        import base64

        assert base64.b64decode(stored).decode() == v.strip(), k
    n_long = int(stack.sql(f"select count(*) from memory_chunks where source_type='episode' and source_id={ids['long']}"))
    assert n_long >= math.ceil(len(bodies["long"]) / CHUNK)
    assert stack.sql("select distinct vector_dims(embedding) from memory_chunks") == "1024"


def test_idempotent_under_concurrency(client, stack):
    with ThreadPoolExecutor(16) as ex:
        res = list(ex.map(lambda _: client.remember("동시에 같은 기록", idempotency_key="race:1"), range(40)))
    assert len({r["id"] for r in res}) == 1 and sum(r["created"] for r in res) == 1
    assert stack.sql("select count(*) from memory_episodes where idempotency_key='race:1'") == "1"
    assert (
        stack.sql(
            "select count(*) from memory_chunks c join memory_episodes e on e.id=c.source_id and c.source_type='episode' where e.idempotency_key='race:1'"
        )
        == "1"
    )


def test_concurrent_distinct_writes(client, stack):
    with ThreadPoolExecutor(16) as ex:
        res = list(ex.map(lambda i: client.remember(f"병렬 기록 {i}", idempotency_key=f"par:{i}"), range(300)))
    assert all(r["created"] for r in res)
    assert stack.sql("select count(*) from memory_episodes where idempotency_key like 'par:%'") == "300"


def test_server_redacts_secrets(client, stack):
    secret = "sk-ant-api03-" + "Z" * 40  # allow-secret
    eid = client.remember(f"키는 {secret} 이다", idempotency_key="sec:1")["id"]
    client.upload_lines("sec-session", [{"uuid": "l1", "role": "user", "text": f"password=SuperSecret123 그리고 {secret}"}])  # allow-secret
    assert secret not in stack.sql(f"select body from memory_episodes where id={eid}")
    row = stack.sql("select text from memory_raw_lines where session_id='sec-session'")
    assert secret not in row and "SuperSecret123" not in row
    assert int(stack.sql(f"select count(*) from memory_chunks where text like '%{secret[:20]}%'")) == 0


def test_session_lines_dedupe_and_order(client, stack):
    lines = [
        {"uuid": f"u{i:04d}", "role": "user" if i % 2 == 0 else "assistant", "text": f"줄 {i} 확정된 사실 내용입니다"} for i in range(1000)
    ]
    a = client.upload_lines("order-session", lines, repo="it-repo")
    b = client.upload_lines("order-session", lines, repo="it-repo")
    assert (a["inserted"], b["inserted"], b["duplicates"]) == (1000, 0, 1000)
    uuids = stack.sql("select line_uuid from memory_raw_lines where session_id='order-session' order by id").split()
    assert uuids == [ln["uuid"] for ln in lines]


def test_pipeline_then_doctor(client, stack):
    # 기억 방을 따로 둔다. 같은 방이면 앞 테스트의 1000줄이 작업자 처리 시점에 따라 검색 후보를 채워 1등이 바뀐다.
    prof = "it-pipe"
    client.upload_lines(
        "pipe-session",
        [
            {"uuid": "p1", "role": "user", "text": "[work/it-deploy] 통합 테스트 배포는 docker compose 로 한다"},
            {"uuid": "p2", "role": "assistant", "text": "[work/it-deploy] 포트는 MEMORY_PORT 로 바꿀 수 있다"},
        ],
        profile=prof,
        repo="it-repo",
    )
    stack.wait_jobs()
    page = client.page("work", "it-deploy", profile=prof)
    assert page["page"]["version"] >= 1 and "docker compose" in page["page"]["current"]
    hits = client.recall("통합 테스트 배포 방법", profile=prof, repo="it-repo")
    assert hits and hits[0].page == "work/it-deploy"
    d = stack.server("folio-memory-server", "doctor")
    assert _broken(d.stdout) == []


def test_durable_across_restart(client, stack):
    before = stack.sql("select count(*), coalesce(sum(length(body)),0) from memory_episodes")
    stack.compose("restart", "postgres", "server", "worker")
    stack.wait_healthy()
    assert stack.sql("select count(*), coalesce(sum(length(body)),0) from memory_episodes") == before
    assert MemoryClient(url=stack.url, api_key=stack.admin_key).recall("병렬 기록 7", top_k=3)  # allow-secret


def test_backup_restore_roundtrip(stack):
    """pg_dump → 새 DB에 복원 → 내용 지문이 같고, 복원본 점검도 통과, 색인을 다시 만들어도 같은 조각."""
    pg = f"{stack.compose('ps', '-q', 'postgres').stdout.strip()}"

    def run(*a):
        return __import__("subprocess").run(["docker", "exec", "-e", PGOPTIONS, pg, *a], capture_output=True, text=True, check=True)

    run(
        "sh",
        "-c",
        "pg_dump -U folio_memory -Fc folio_memory > /tmp/b.dump && dropdb -U folio_memory --if-exists restored && createdb -U folio_memory restored && pg_restore -U folio_memory -d restored /tmp/b.dump",
    )
    fp = (
        "select md5(string_agg(x, ',' order by x)) from ("
        " select 'e'||id||content_hash as x from memory_episodes union all"
        " select 'l'||id||md5(text) from memory_raw_lines union all"
        " select 'p'||id||version||md5(current) from memory_pages union all"
        " select 'c'||source_type||source_id||'.'||chunk_index||content_hash from memory_chunks) t"
    )

    def q(db):
        return run("psql", "-U", "folio_memory", "-d", db, "-At", "-c", fp).stdout.strip()

    assert q("folio_memory") == q("restored")
    doc = stack.server("sh", "-c", 'MEMORY_DATABASE_URL="${MEMORY_DATABASE_URL%/*}/restored" folio-memory-server doctor')
    assert _broken(doc.stdout) == []
    ri = stack.server("sh", "-c", 'MEMORY_DATABASE_URL="${MEMORY_DATABASE_URL%/*}/restored" folio-memory-server reindex')
    assert ri.returncode == 0, ri.stderr[-2000:]
    chunks = "select md5(string_agg(source_type||source_id||'.'||chunk_index||content_hash||md5(embedding::text), ',' order by source_type, source_id, chunk_index)) from memory_chunks"
    assert (
        run("psql", "-U", "folio_memory", "-d", "folio_memory", "-At", "-c", chunks).stdout
        == run("psql", "-U", "folio_memory", "-d", "restored", "-At", "-c", chunks).stdout
    )


def test_append_only_has_no_api_path(client, stack):
    """에피소드를 바꾸거나 지우는 API는 없다. DB에서 직접 해도 막힌다."""
    import subprocess

    eid = client.remember("지우면 안 되는 기록", idempotency_key="ao:1")["id"]
    r = subprocess.run(
        [
            "docker",
            "exec",
            "-e",
            PGOPTIONS,
            f"{stack.compose('ps', '-q', 'postgres').stdout.strip()}",
            "psql",
            "-U",
            "folio_memory",
            "-d",
            "folio_memory",
            "-c",
            f"delete from memory_episodes where id={eid}",
        ],
        capture_output=True,
        text=True,
    )
    assert r.returncode != 0 and "append-only" in r.stderr
