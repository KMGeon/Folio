from folio_memory_server.ingest import episodes
from folio_memory_server.search import reindex as reindex_mod
from folio_memory_server.search import service as search
from folio_memory_server.worker import runner as worker


def ep(app, body, key, profile="personal", repo=None):
    return episodes.add_episode(app, account="acct", profile=profile, kind="event", body=body, idempotency_key=key, repo=repo)[0]


def test_keyword_exact_token(app):
    for i in range(30):
        ep(app, f"평범한 작업 기록 {i} 서버 배포 로그 확인", f"n{i}")
    target = ep(app, "주문 오류 코드 XQ-9931 은 재고 동기화 실패", "t")
    res = search.search(app, account="acct", profiles=["personal"], include_shared=False, query="XQ-9931", top_k=3)["results"]
    assert res[0]["source_id"] == target


def test_repo_boost(app):
    ep(app, "배포 스크립트는 deploy.sh 를 쓴다", "a", repo="other-repo")
    b = ep(app, "배포 스크립트는 deploy.sh 를 쓴다 ", "b", repo="folio-ai")
    res = search.search(app, account="acct", profiles=["personal"], include_shared=False, query="배포 스크립트 deploy.sh", repo="folio-ai")[
        "results"
    ]
    assert res[0]["source_id"] == b


def test_profile_isolation_and_lock(client, app, admin_h, make_key):
    ep(app, "회사 비밀 프로젝트 코드명 블루버드", "w", profile="work")
    ep(app, "개인 취미 프로젝트 코드명 블루버드", "p", profile="personal")
    work_locked = make_key(profile="work")
    r = client.post("/api/memory/recall", headers=work_locked, json={"query": "코드명 블루버드", "profile": "personal"}).json()
    assert r["profile"] == "work" and all(x["profile"] == "work" for x in r["results"]) and r["results"]
    open_key = make_key()
    r = client.post("/api/memory/recall", headers=open_key, json={"query": "코드명 블루버드", "repo": "acme-admin-back"}).json()
    assert r["profile"] == "work"
    r = client.post("/api/memory/recall", headers=open_key, json={"query": "코드명 블루버드", "repo": "folio-ai"}).json()
    assert r["profile"] == "personal" and all(x["profile"] == "personal" for x in r["results"])
    assert client.post("/api/memory/recall", headers=open_key, json={"query": "x", "profile": "Bad!"}).status_code == 422


def test_shared_pages_need_reads_shared(client, app, make_key):
    with app.db.raw_tx() as conn:
        pid = conn.execute("""insert into memory_pages (account, profile, type, slug, title, summary, current)
                              values ('acct', null, 'playbook', 'oracle-ssh', 'oracle ssh', '접속법', 'ssh oracle 로 접속한다') returning id""").fetchone()[
            "id"
        ]
    reindex_mod.reindex(app, "acct")
    no = make_key()
    yes = make_key(reads_shared=True)
    body = {"query": "oracle ssh 접속"}
    assert not client.post("/api/memory/recall", headers=no, json=body).json()["results"]
    assert client.post("/api/memory/recall", headers=yes, json=body).json()["results"][0]["source_id"] == pid


def test_auth_and_brief(client, make_key, admin_h):
    assert client.post("/api/memory/recall", json={"query": "x"}).status_code == 401
    assert client.post("/api/memory/recall", headers={"Authorization": "Bearer nope"}, json={"query": "x"}).status_code == 401
    k = make_key()
    assert client.get("/api/memory/brief", headers=k).json() == {"USER": "", "MEMORY": ""}
    assert client.put("/api/memory/brief", headers=k, json={"kind": "USER", "body": "x"}).status_code == 403
    assert (
        client.put("/api/memory/brief", headers=admin_h, json={"kind": "USER", "body": "무건님. 한국어로 답한다."}).json()["status"]
        == "applied"
    )
    assert client.put("/api/memory/brief", headers=admin_h, json={"kind": "MEMORY", "body": "가" * 3990}).status_code == 422  # 합계 4,000자
    inj = make_key(inject_briefs=True)
    assert client.get("/api/memory/brief", headers=inj).json()["USER"].startswith("무건님")
    assert client.get("/api/memory/brief", headers=k).json()["USER"] == ""


def test_episodes_api_idempotent_and_dream_scheduled(client, admin_h, app):
    body = {"body": "postgres 는 17 버전을 쓴다", "idempotency_key": "x1", "repo": "folio-ai"}
    a = client.post("/api/memory/episodes", headers=admin_h, json=body).json()
    b = client.post("/api/memory/episodes", headers=admin_h, json=body).json()
    assert a["created"] and not b["created"] and a["id"] == b["id"]
    with app.db.raw_tx() as conn:
        jobs = conn.execute("select kind, dedupe_key from memory_jobs").fetchall()
    assert jobs == [{"kind": "dream", "dedupe_key": "dream:acct:personal"}]


def test_mcp(client, admin_h, app):
    init = client.post(
        "/mcp", headers=admin_h, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}
    ).json()
    assert init["result"]["serverInfo"]["name"] == "folio-memory"
    assert client.post("/mcp", headers=admin_h, json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    tools = client.post("/mcp", headers=admin_h, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}).json()["result"]["tools"]
    assert {t["name"] for t in tools} == {"memory_search", "memory_page", "memory_remember", "memory_history"}

    def call(name, args):
        return client.post(
            "/mcp", headers=admin_h, json={"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": name, "arguments": args}}
        ).json()["result"]

    assert not call("memory_remember", {"text": "[work/folio-memory] 검색 리랭커는 rerank-3-lite"})["isError"]
    worker.drain(app)
    found = call("memory_search", {"query": "검색 리랭커"})
    assert "rerank-3-lite" in found["content"][0]["text"]
    page = call("memory_page", {"type": "work", "slug": "folio-memory"})
    assert "rerank-3-lite" in page["content"][0]["text"]
    hist = call("memory_history", {"type": "work", "slug": "folio-memory"})
    assert not hist["isError"]
    assert call("memory_page", {"type": "work", "slug": "nope"})["isError"]


def test_usage(client, admin_h, app):
    ep(app, "사용량 확인용 기록입니다", "u1")
    client.post("/api/memory/recall", headers=admin_h, json={"query": "사용량"})
    u = client.get("/api/memory/usage", headers=admin_h).json()["usage"]
    purposes = {r["purpose"] for r in u}
    assert {"embed", "recall_embed"} <= purposes
