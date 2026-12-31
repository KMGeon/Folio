"""memory 읽기 경로 지연 재기: 가짜 에피소드·조각을 N개 넣고 /recall · /episodes · /brief 의 p50/p95를 잰다.

    uv run python scripts/bench.py                       # 임시 Postgres 컨테이너, 0001(before)과 최신(after)을 번갈아
    uv run python scripts/bench.py --n 2000 --runs 20 --rounds 1   # 빨리 한 번
    uv run python scripts/bench.py --database-url postgresql://...   # 이미 있는 빈 시험 DB (운영 DB 금지)

임베딩은 무작위 단위 벡터, 질의 임베딩은 가짜 모델(네트워크 없음), 리랭커 없음 → DB 경로만 잰다.
조각은 그 가짜 모델로 쓴 것으로 적는다: /recall의 뜻 후보 문장은 검색용 모델과 같은 모델로 쓰인 조각만 본다.
결과는 표로 찍고 --json 파일로도 남긴다. 숫자는 docs/PERFORMANCE.md에 옮긴다.
"""

from __future__ import annotations

import argparse
import json
import platform
import random
import socket
import statistics
import subprocess
import sys
import time
import uuid

import numpy as np
import psycopg
from alembic import command
from pgvector.psycopg import register_vector

from folio_memory_server import config, container
from folio_memory_server.db.migrate import alembic_config, ensure_schema
from folio_memory_server.db.pool import connect_args
from folio_memory_server.providers.fake import FakeEmbedder

IMAGE = "folio-memory-postgres:0.8.7-bigm"
DIM = 1024
ACCOUNT = "bench"
PROFILES = [("personal", 0.5), ("work", 0.4), ("side", 0.1)]
KINDS = [("note", 0.6), ("event", 0.3), ("legacy", 0.1)]


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def start_postgres() -> tuple[str, str]:
    port, name = _free_port(), f"fm-bench-{uuid.uuid4().hex[:8]}"
    subprocess.run(
        ["docker", "run", "-d", "--rm", "--name", name, "--shm-size=1g", "-e", "POSTGRES_PASSWORD=bench", "-e", "POSTGRES_DB=fm"]
        + ["-p", f"127.0.0.1:{port}:5432", IMAGE],
        check=True,
        capture_output=True,
    )
    url = f"postgresql://postgres:bench@127.0.0.1:{port}/fm"  # allow-secret
    for _ in range(120):
        try:
            with psycopg.connect(url, connect_timeout=2) as c:
                c.execute("select 1")
            return url, name
        except psycopg.OperationalError:
            time.sleep(0.5)
    raise RuntimeError("postgres did not start")


def vocabulary(rng: random.Random, n: int = 3000) -> list[str]:
    syl = "가나다라마바사아자차카타파하거너더러머버서어저처커터퍼허고노도로모보소오조초코토포호구누두루무부수우주추쿠투푸후"
    words = set()
    while len(words) < n:
        if rng.random() < 0.6:
            words.add("".join(rng.choice(syl) for _ in range(rng.randint(2, 4))))
        else:
            words.add("".join(rng.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(rng.randint(3, 9))))
    return sorted(words)


def pick(rng: random.Random, table):
    x, acc = rng.random(), 0.0
    for v, w in table:
        acc += w
        if x <= acc:
            return v
    return table[-1][0]


def unit_vectors(rng: np.random.Generator, n: int) -> np.ndarray:
    v = rng.standard_normal((n, DIM), dtype=np.float32)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    return v


def seed(url: str, schema: str | None, n: int, seed_: int) -> dict:
    rng, nrng = random.Random(seed_), np.random.default_rng(seed_)
    words = vocabulary(rng)
    t0 = time.perf_counter()
    with psycopg.connect(url, **connect_args(schema)) as c:
        register_vector(c)
        c.execute("set maintenance_work_mem = '512MB'")
        eps = []
        for i in range(n):
            # 맨 처음 50개는 작은 계정 (최신순 목록이 큰 계정 행을 다 건너뛰어야 닿는다)
            acct = "tiny" if i < 50 else ACCOUNT if rng.random() < 0.8 else "other"
            body = " ".join(rng.choice(words) for _ in range(rng.randint(15, 60)))
            eps.append(
                (acct, pick(rng, PROFILES), pick(rng, KINDS), body, f"bench:{i}", uuid.uuid4().hex, rng.choice(["repo-a", "repo-b", None]))
            )
        with c.cursor().copy("copy memory_episodes (account, profile, kind, body, idempotency_key, content_hash, repo) from stdin") as cp:
            for e in eps:
                cp.write_row(e)
        ids = [r[0] for r in c.execute("select id from memory_episodes order by id")]
        n_pages = max(n // 20, 1)
        for j in range(n_pages):
            acct = ACCOUNT if j % 5 else "other"
            current = " ".join(rng.choice(words) for _ in range(rng.randint(80, 300)))
            c.execute(
                "insert into memory_pages (account, profile, type, slug, title, summary, current) values (%s,%s,'work',%s,%s,%s,%s)",
                (acct, pick(rng, PROFILES), f"p-{j}", f"page {j}", current[:150], current[:5000]),
            )
        pages = c.execute("select id, account, profile, current from memory_pages order by id").fetchall()
        vecs = unit_vectors(nrng, len(eps) + len(pages))
        with c.cursor().copy(
            "copy memory_chunks (account, profile, source_type, source_id, chunk_index, text, content_hash, embedding, embed_model, repo) "
            "from stdin with (format binary)"
        ) as cp:
            cp.set_types(["text", "text", "text", "int8", "int4", "text", "text", "vector", "text", "text"])
            for k, (eid, e) in enumerate(zip(ids, eps, strict=True)):
                cp.write_row((e[0], e[1], "episode", eid, 0, e[3], e[5], vecs[k], FakeEmbedder.model, e[6]))
            for k, (pid, acct, prof, current) in enumerate(pages, start=len(eps)):
                cp.write_row((acct, prof, "page", pid, 0, current[:1200], uuid.uuid4().hex, vecs[k], FakeEmbedder.model, None))
        # 절반은 페이지에 반영된(used) 노트, 일부는 kept
        used = [(eid, pages[eid % len(pages)][0]) for eid in ids if eid % 2 == 0]
        with c.cursor().copy("copy memory_episode_marks (episode_id, outcome, page_id, page_version) from stdin") as cp:
            for eid, pid in used:
                cp.write_row((eid, "used", pid, 1))
            for eid in ids:
                if eid % 10 == 1:
                    cp.write_row((eid, "kept", None, None))
        for kind, body in (("shared", "사용자님은 한국어로 답을 받는다."), ("claude-code", "folio 기억 요약")):
            for v in range(1, 6):
                c.execute(
                    "insert into memory_briefs (account, scope, body, version) values (%s,%s,%s,%s)", (ACCOUNT, kind, f"{body} v{v}", v)
                )
        c.commit()
        c.autocommit = True
        c.execute("vacuum analyze")
    return {"episodes": len(eps), "pages": len(pages), "seconds": round(time.perf_counter() - t0, 1), "words": words}


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    k = max(0, min(len(xs) - 1, round(p / 100 * len(xs) + 0.5) - 1))
    return xs[k]


def measure(url: str, schema: str | None, runs: int, words: list[str], seed_: int) -> dict[str, list[float]]:
    """요청마다 runs번 (앞 5번 데우기 뺌). 요청 이름 → 걸린 ms 목록."""
    from fastapi.testclient import TestClient

    from folio_memory_server.main import create_app
    from folio_memory_server.shared import state
    from folio_memory_server.shared.auth import create_key

    s = config.Settings(
        database_url=url,
        admin_key=None,
        default_account=ACCOUNT,
        voyage_api_key=None,
        anthropic_api_key=None,
        fake_models=True,
        db_schema=schema,
    )
    app = container.build(s)
    with app.db.tx() as sess:
        _, raw = create_key(sess, ACCOUNT, "bench", reads_shared=True, inject_briefs=True)
        _, raw_tiny = create_key(sess, "tiny", "bench-tiny")
    h = {"X-API-Key": raw}
    tiny = {"X-API-Key": raw_tiny}  # allow-secret
    state.STATE["app"], state.STATE["owned"] = app, False
    rng = random.Random(seed_ + 1)
    with app.db.raw_tx() as c:
        mid = c.execute("select id from memory_episodes where account = %s order by id limit 1 offset 8000", (ACCOUNT,)).fetchone()
    mid_id = mid["id"] if mid else 1
    cases = {
        "POST /recall (profile=personal)": lambda: ("post", "/api/memory/recall", {"query": " ".join(rng.sample(words, 3)), "top_k": 10}),
        "POST /recall (profile=work, type=work)": lambda: (
            "post",
            "/api/memory/recall",
            {"query": " ".join(rng.sample(words, 2)), "profile": "work", "type": "work"},
        ),
        "GET /episodes (첫 쪽)": lambda: ("get", "/api/memory/episodes?limit=50", None),
        "GET /episodes (before_id 중간)": lambda: ("get", f"/api/memory/episodes?limit=50&before_id={mid_id}", None),
        "GET /episodes (profile=side)": lambda: ("get", "/api/memory/episodes?profile=side&limit=50", None),
        "GET /episodes (q=단어)": lambda: ("get", f"/api/memory/episodes?q={rng.choice(words)}&limit=50", None),
        "GET /episodes (kind=event)": lambda: ("get", "/api/memory/episodes?kind=event&limit=50", None),
        "GET /episodes (작은 계정, 50개)": lambda: ("get", "/api/memory/episodes?limit=50", "tiny"),
        "GET /episodes (q=드문 글자)": lambda: ("get", "/api/memory/episodes?q=zzqx&limit=50", None),
        "GET /brief": lambda: ("get", "/api/memory/brief", None),
        "GET /stats": lambda: ("get", "/api/memory/stats", None),
    }
    out: dict[str, list[float]] = {}
    with TestClient(create_app()) as client:
        for name, make in cases.items():
            times = []
            for i in range(runs + 5):
                method, path, body = make()
                t = time.perf_counter()
                if method == "post":
                    r = client.post(path, json=body, headers=h)
                else:
                    r = client.get(path, headers=tiny if body == "tiny" else h)
                dt = (time.perf_counter() - t) * 1000
                if r.status_code != 200:
                    raise RuntimeError(f"{name}: {r.status_code} {r.text[:200]}")
                if i >= 5:  # 처음 5번은 데우기
                    times.append(dt)
            out[name] = times
    app.close()
    return out


def summarize(times: dict[str, list[float]]) -> list[dict]:
    return [{"case": k, "p50_ms": round(statistics.median(v), 2), "p95_ms": round(pct(v, 95), 2), "n": len(v)} for k, v in times.items()]


def set_revision(url: str, schema: str | None, rev: str) -> str:
    cfg = alembic_config(url, schema)
    with psycopg.connect(url, **connect_args(schema)) as c:
        row = c.execute("select version_num from alembic_version").fetchone()
    current = row[0] if row else None
    if rev == "head" or (current and rev > current):
        command.upgrade(cfg, rev)
    elif current != rev:
        command.downgrade(cfg, rev)
    with psycopg.connect(url, autocommit=True, **connect_args(schema)) as c:
        c.execute("analyze")
        row = c.execute("select version_num from alembic_version").fetchone()
    return row[0] if row else "?"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20000, help="에피소드 수 (조각 = 에피소드 + 페이지)")
    ap.add_argument("--runs", type=int, default=100, help="한 판에 요청마다 몇 번")
    ap.add_argument("--rounds", type=int, default=3, help="before/after를 번갈아 몇 판 (기계 부하 흔들림을 고르게)")
    ap.add_argument("--before", default="0001", help="비교할 옛 마이그레이션 (색인 추가 전)")
    ap.add_argument("--after", default="head")
    ap.add_argument("--database-url", help="빈 시험 DB. 없으면 임시 컨테이너를 띄운다 (운영 DB 금지)")
    ap.add_argument("--schema", default="memory")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--json", help="결과를 이 파일에도 쓴다")
    ap.add_argument("--keep", action="store_true", help="임시 컨테이너를 남긴다")
    a = ap.parse_args(argv)
    name = None
    url = a.database_url
    if not url:
        url, name = start_postgres()
    try:
        schema = config.schema_name(a.schema)
        if schema:
            with psycopg.connect(url, autocommit=True) as c:
                ensure_schema(c, schema)
        command.upgrade(alembic_config(url, schema), a.before)
        info = seed(url, schema, a.n, a.seed)  # 같은 데이터로 before/after를 잰다
        words = info.pop("words")
        pooled: dict[str, dict[str, list[float]]] = {"before": {}, "after": {}}
        revs = {}
        for _ in range(a.rounds):
            for label, rev in (("before", a.before), ("after", a.after)):
                revs[label] = set_revision(url, schema, rev)
                for k, v in measure(url, schema, a.runs, words, a.seed).items():
                    pooled[label].setdefault(k, []).extend(v)
        with psycopg.connect(url, **connect_args(schema)) as c:
            pg = c.execute("show server_version").fetchone()
        meta = {
            "before": revs["before"],
            "after": revs["after"],
            "postgres": pg[0] if pg else None,
            "machine": f"{platform.system()} {platform.machine()}",
            "rounds": a.rounds,
            "runs_per_round": a.runs,
            **info,
        }
        before, after = summarize(pooled["before"]), summarize(pooled["after"])
        print(
            f"\n## 에피소드 {info['episodes']} · 페이지 {info['pages']} · {a.rounds}판 × {a.runs}회 · "
            f"before={meta['before']} after={meta['after']}\n"
        )
        print("| 요청 | before p50 | before p95 | after p50 | after p95 |\n|---|---:|---:|---:|---:|")
        for b, x in zip(before, after, strict=True):
            print(f"| {b['case']} | {b['p50_ms']} | {b['p95_ms']} | {x['p50_ms']} | {x['p95_ms']} |")
        if a.json:
            with open(a.json, "w") as f:
                json.dump({"meta": meta, "before": before, "after": after}, f, ensure_ascii=False, indent=1)
    finally:
        if name and not a.keep:
            subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
