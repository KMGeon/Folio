import dataclasses
import json
from datetime import UTC, datetime, time, timedelta
from importlib.metadata import version
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import insert

from folio_memory_server.db.models import UsageRow
from folio_memory_server.ingest import episodes
from folio_memory_server.providers.base import NotConfigured
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.search import candidates, gate
from folio_memory_server.search import reindex as reindex_mod
from folio_memory_server.search import service as search
from folio_memory_server.shared import state
from folio_memory_server.worker import runner as worker


def ep(app, body, key, profile="personal", repo=None, at=None):
    return episodes.add_episode(
        app, account="acct", profile=profile, kind="event", body=body, idempotency_key=key, repo=repo, occurred_at=at
    )[0]


def test_keyword_exact_token(app):
    for i in range(30):
        ep(app, f"평범한 작업 기록 {i} 서버 배포 로그 확인", f"n{i}")
    target = ep(app, "주문 오류 코드 XQ-9931 은 재고 동기화 실패", "t")
    res = search.search(app, account="acct", profiles=["personal"], include_shared=False, query="XQ-9931", top_k=3)["results"]
    assert res[0]["source_id"] == target


def test_keyword_search_ignores_case(app):
    """오류 코드·환경 변수·클래스 이름은 대문자가 든 채 저장된다. 낱말 검색이 그런 말을 어떻게 적어 물어도 찾아야 한다."""
    code = ep(app, "주문 오류 코드 XQ-9931 은 재고 동기화 실패다", "c1")
    name = ep(app, "환경 변수 MEMORY_SERVICE_KEY 는 서버와 같아야 한다", "c2")
    cls = ep(app, "재정렬은 VoyageReranker 클래스가 맡는다", "c3")
    lower = ep(app, "소문자로 적은 오류 코드 zz-1234 도 있다", "c4")

    def by_keyword(query):  # 뜻 검색과 섞이기 전의 낱말 후보
        found = search.search(app, account="acct", profiles=["personal"], include_shared=False, query=query, trace=True)
        return found["trace"]["keyword"]

    asked = {
        code: ("XQ-9931", "xq-9931", "Xq-9931"),
        name: ("MEMORY_SERVICE_KEY", "memory_service_key"),
        cls: ("VoyageReranker", "voyagereranker", "VOYAGERERANKER"),
        lower: ("zz-1234", "ZZ-1234"),
    }
    for note, queries in asked.items():
        for query in queries:
            assert by_keyword(query) == [("episode", note)], query
    # 맞은 낱말 수가 같으면 질문과 글자가 더 닮은 노트가 앞에 온다. 닮은 정도도 대소문자를 가리지 않고 잰다
    wordy = ep(app, "배포 점검표: 디스크, 메모리, 인증서, 백업을 본 뒤 DEPLOY_HEALTH_URL 값이 맞는지 확인한다", "c5")
    brief = ep(app, "DEPLOY_HEALTH_URL 은 상태 확인 주소다", "c6")
    for query in ("deploy_health_url", "DEPLOY_HEALTH_URL"):
        assert by_keyword(query) == [("episode", brief), ("episode", wordy)], query


def test_repo_boost(app):
    ep(app, "배포 스크립트는 deploy.sh 를 쓴다", "a", repo="other-repo")
    b = ep(app, "배포 스크립트는 deploy.sh 를 쓴다 ", "b", repo="shop")
    res = search.search(app, account="acct", profiles=["personal"], include_shared=False, query="배포 스크립트 deploy.sh", repo="shop")[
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
    r = client.post("/api/memory/recall", headers=open_key, json={"query": "코드명 블루버드", "repo": "shop"}).json()
    assert r["profile"] == "personal" and all(x["profile"] == "personal" for x in r["results"])
    assert client.post("/api/memory/recall", headers=open_key, json={"query": "x", "profile": "Bad!"}).status_code == 422


def test_shared_pages_need_reads_shared(client, app, make_key):
    with app.db.raw_tx() as conn:
        pid = conn.execute("""insert into memory_pages (account, profile, type, slug, title, summary, current)
                              values ('acct', null, 'playbook', 'server-ssh', 'server ssh', '접속법', 'ssh main 로 접속한다') returning id""").fetchone()[
            "id"
        ]
    reindex_mod.reindex(app, "acct")
    no = make_key()
    yes = make_key(reads_shared=True)
    body = {"query": "server ssh 접속"}
    assert not client.post("/api/memory/recall", headers=no, json=body).json()["results"]
    assert client.post("/api/memory/recall", headers=yes, json=body).json()["results"][0]["source_id"] == pid


def test_auth_and_brief(client, make_key, admin_h):
    assert client.post("/api/memory/recall", json={"query": "x"}).status_code == 401
    assert client.post("/api/memory/recall", headers={"Authorization": "Bearer nope"}, json={"query": "x"}).status_code == 401
    k = make_key()
    assert client.get("/api/memory/brief", headers=k).json() == {"shared": "", "agent": None, "agent_body": "", "agent_version": 0}
    assert client.put("/api/memory/brief", headers=k, json={"scope": "shared", "body": "x"}).status_code == 403

    def put(scope, body):
        return client.put("/api/memory/brief", headers=admin_h, json={"scope": scope, "body": body})

    assert put("shared", "사용자님. 한국어로 답한다.").json() == {"status": "applied", "brief_version": 1}
    assert put("claude-code", "context7로 문서를 찾는다.").json()["brief_version"] == 1
    assert put("shared", "가" * 6001).status_code == 422  # 한 칸 6,000자
    assert put("USER", "예전 칸").status_code == 422  # 예전 칸 이름은 못 쓴다
    assert put("shared", "가" * 6000).json()["brief_version"] == 2  # 칸마다 따로 세므로 합계는 상관없다
    put("shared", "사용자님. 한국어로 답한다.")
    inj = make_key(inject_briefs=True)
    got = client.get("/api/memory/brief?agent=claude-code", headers=inj).json()
    assert got == {
        "shared": "사용자님. 한국어로 답한다.",
        "agent": "claude-code",
        "agent_body": "context7로 문서를 찾는다.",
        "agent_version": 1,
    }
    assert client.get("/api/memory/brief?agent=antigravity", headers=inj).json()["agent_body"] == ""  # 다른 에이전트 칸은 안 받는다
    assert (
        client.get("/api/memory/brief", headers=make_key(inject_briefs=True, agent="claude-code"))
        .json()["agent_body"]
        .startswith("context7")
    )
    assert client.get("/api/memory/brief?agent=claude-code", headers=k).json()["shared"] == ""  # 브리프 받기 꺼진 키
    listed = client.get("/api/memory/briefs", headers=admin_h).json()
    assert listed["limit"] == 6000
    assert [s["scope"] for s in listed["scopes"]] == ["shared", "claude-code"]
    assert {s["scope"]: s["version"] for s in listed["scopes"]}["shared"] == 3
    assert all(s["body"] == "" for s in client.get("/api/memory/briefs", headers=k).json()["scopes"])  # 브리프 받기 꺼진 키


def _service(agent=None, admin=True):
    """server가 토큰 대신 보내는 머리글 (서비스 키 방식). 마스터 계정 토큰은 admin도 붙는다."""
    h = {"X-Folio-Service-Key": "service-test-key", "X-Folio-Account": "acct", "X-Folio-Inject-Briefs": "1"}  # allow-secret
    if agent:
        h["X-Folio-Agent"] = agent
    if admin:
        h["X-Folio-Admin"] = "1"
    return h


def test_agent_manages_only_its_own_brief(client, app):
    """에이전트 이름을 밝힌 요청(관리자 계정이어도)은 자기 칸만 고친다. 공용·남의 칸은 사람(이름을 밝히지 않은 관리자 세션)만."""
    person, laptop, home = _service(), _service("laptop"), _service("home-server", admin=False)

    def put(h, scope, body, base=None):
        return client.put("/api/memory/brief", headers=h, json={"scope": scope, "body": body, "base_version": base})

    assert put(person, "shared", "사용자님").json()["status"] == "applied"
    assert put(laptop, "shared", "몰래 고침").status_code == 403
    assert put(laptop, "home-server", "남의 칸").status_code == 403
    assert put(home, "home-server", "집 서버는 ~/projects 아래").json() == {"status": "applied", "brief_version": 1}
    assert put(laptop, "laptop", "워크트리마다 따로", 0).json()["brief_version"] == 1
    assert put(laptop, "laptop", "옛 판을 보고 고침", 0).json() == {"status": "stale"}  # 그사이 바뀜 → 덮어쓰지 않는다

    # 칸 목록: 브리프를 받아 간 에이전트 칸이 생긴다 (memory는 server 토큰 목록을 모른다)
    assert client.get("/api/memory/brief", headers=_service("research-bot", admin=False)).json()["agent_body"] == ""
    listed = {s["scope"]: s for s in client.get("/api/memory/briefs", headers=person).json()["scopes"]}
    assert list(listed) == ["shared", "home-server", "laptop", "research-bot"]
    assert (listed["shared"]["edited_by"], listed["laptop"]["edited_by"], listed["research-bot"]["edited_by"]) == ("person", "laptop", None)
    got = client.get("/api/memory/brief", headers=laptop).json()
    assert got == {"shared": "사용자님", "agent": "laptop", "agent_body": "워크트리마다 따로", "agent_version": 1}
    with app.db.raw_tx() as conn:
        assert conn.execute("select body from memory_briefs where scope='shared' order by version desc").fetchone()["body"] == "사용자님"


def test_mcp_tells_the_installed_version(client, make_key):
    hello = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}
    info = client.post("/mcp", headers=make_key(), json=hello).json()["result"]["serverInfo"]
    assert info == {"name": "folio-memory", "version": version("folio-memory-server")}


def test_mcp_brief_without_an_agent_name(client, app):
    """이름을 밝히지 않은 요청: 읽기는 REST와 같이 공용 칸을 주고, 고치기는 막으며 이름을 정하는 법을 알려 준다."""
    put = client.put("/api/memory/brief", headers=_service(), json={"scope": "shared", "body": "- 표로 답한다"})
    assert put.json()["status"] == "applied"
    nameless = _service(admin=False)

    def call(name, args):
        msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        r = client.post("/mcp", headers=nameless, json=msg).json()["result"]
        return r["isError"], r["content"][0]["text"]

    failed, text = call("memory_brief", {})
    assert not failed
    assert json.loads(text) == {"shared": "- 표로 답한다", "agent": None, "agent_body": "", "agent_version": 0}
    assert json.loads(text) == client.get("/api/memory/brief", headers=nameless).json()
    failed, text = call("memory_brief_update", {"body": "몰래 고침", "base_version": 1})
    assert failed and "folio-memory set-agent" in text and "X-Agent-Id" in text
    with app.db.raw_tx() as conn:
        assert [r["body"] for r in conn.execute("select body from memory_briefs").fetchall()] == ["- 표로 답한다"]
        assert conn.execute("select count(*) as n from memory_brief_agents").fetchone()["n"] == 0


def test_mcp_brief_update_own_scope(client, app):
    h = _service("laptop")

    def call(name, args):
        msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        return client.post("/mcp", headers=h, json=msg).json()["result"]

    names = [
        t["name"]
        for t in client.post("/mcp", headers=h, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).json()["result"]["tools"]
    ]
    assert {"memory_brief", "memory_brief_update"} <= set(names)
    first = json.loads(call("memory_brief", {})["content"][0]["text"])
    assert (first["agent"], first["agent_version"]) == ("laptop", 0)
    ok = call("memory_brief_update", {"body": "- 브라우저는 Firefox", "base_version": 0})
    assert not ok["isError"] and json.loads(ok["content"][0]["text"])["scope"] == "laptop"
    stale = call("memory_brief_update", {"body": "옛 판", "base_version": 0})
    assert stale["isError"] and "다시 읽고" in stale["content"][0]["text"]
    assert json.loads(call("memory_brief", {})["content"][0]["text"])["agent_body"] == "- 브라우저는 Firefox"


def test_episodes_api_idempotent_and_dream_scheduled(client, admin_h, app):
    body = {"body": "postgres 는 17 버전을 쓴다", "idempotency_key": "x1", "repo": "shop"}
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
    assert {t["name"] for t in tools} == {
        "memory_search",
        "memory_related",
        "memory_page",
        "memory_remember",
        "memory_history",
        "memory_brief",
        "memory_brief_update",
    }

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


def test_usage_days_follow_the_set_time_zone(client, admin_h, app):
    zone = ZoneInfo("Asia/Seoul")
    today = datetime.now(zone).date()
    midnight = datetime.combine(today, time.min, zone)
    with app.db.tx() as s:
        for at in (midnight, midnight - timedelta(minutes=1), midnight - timedelta(days=1, minutes=1)):
            s.execute(insert(UsageRow).values(account="acct", provider="fake", model="m", purpose="dream", created_at=at))

    def days(n):
        rows = client.get(f"/api/memory/usage?days={n}", headers=admin_h).json()["usage"]
        return {r["day"]: r["calls"] for r in rows}

    yesterday = (today - timedelta(days=1)).isoformat()
    assert days(2) == {today.isoformat(): 1, yesterday: 1}
    assert days(1) == {today.isoformat(): 1}


def _related(client, key, **body):
    return client.post("/api/memory/related", headers=key, json=body)


def test_related_neighbors_exclude_self_and_other_profiles(client, app, make_key):
    a = ep(app, "메인 서버 배포는 deploy.sh 스크립트로 한다", "d1")
    b = ep(app, "메인 서버 배포 스크립트 deploy.sh 는 CI 뒤에 돈다", "d2")
    ep(app, "점심 메뉴는 김치찌개와 된장찌개", "l1")
    ep(app, "메인 서버 배포 deploy.sh 회사 쪽", "w1", profile="work")
    k = make_key()
    r = _related(client, k, id=f"episode:{a}", top_k=3).json()
    assert r["source"] == f"episode:{a}" and r["profile"] == "personal"
    ids = [x["id"] for x in r["results"]]
    assert ids[0] == f"episode:{b}"
    assert f"episode:{a}" not in ids
    assert all(x["profile"] == "personal" for x in r["results"])
    assert r["results"][0]["score"] > r["results"][-1]["score"]


def test_related_hidden_or_missing_source_is_404(client, app, make_key):
    w = ep(app, "회사 비밀 프로젝트 코드명 블루버드", "w", profile="work")
    k = make_key()
    assert _related(client, k, id=f"episode:{w}").status_code == 404  # personal 로는 work 기억이 안 보인다
    assert _related(client, k, id="episode:999999").status_code == 404
    assert _related(client, k, id="nope:1").status_code == 422
    assert _related(client, k, id="episode:99999999999999999999").status_code == 422  # bigint 넘는 번호
    assert _related(client, k).status_code == 422
    assert _related(client, k, type="work", slug="missing").status_code == 404


def test_related_by_page_slug_and_mcp(client, app, make_key):
    with app.db.raw_tx() as conn:
        pid = conn.execute("""insert into memory_pages (account, profile, type, slug, title, summary, current)
                              values ('acct', 'personal', 'playbook', 'server-ssh', 'server ssh', '접속법',
                                      'ssh main 로 메인 서버에 접속한다') returning id""").fetchone()["id"]
    reindex_mod.reindex(app, "acct")
    near = ep(app, "메인 서버 ssh 접속은 ssh main 별칭을 쓴다", "n")
    ep(app, "주말 등산 코스는 북한산", "far")
    k = make_key()
    r = _related(client, k, type="playbook", slug="server-ssh", top_k=2).json()
    assert r["source"] == f"page:{pid}" and r["results"][0]["id"] == f"episode:{near}"
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "memory_related", "arguments": {"id": f"page:{pid}"}}}
    out = client.post("/mcp", headers=k, json=msg).json()["result"]
    assert not out["isError"] and f"episode:{near}" in out["content"][0]["text"]
    for args in ({"id": "x"}, {"id": f"page:{pid}", "top_k": "abc"}, {"id": 3}):
        bad = {**msg, "params": {"name": "memory_related", "arguments": args}}
        assert client.post("/mcp", headers=k, json=bad).json()["result"]["isError"]


def test_related_mcp_passes_repo_to_profile(client, app, make_key):
    a = ep(app, "회사 배포 스크립트는 deploy.sh 를 쓴다", "w1", profile="work")
    b = ep(app, "회사 배포 스크립트 deploy.sh 는 CI 뒤에 돈다", "w2", profile="work")
    k = make_key()
    args = {"id": f"episode:{a}", "repo": "acme-admin-back"}
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "memory_related", "arguments": args}}
    out = client.post("/mcp", headers=k, json=msg).json()["result"]
    assert not out["isError"] and f"episode:{b}" in out["content"][0]["text"]


def _page(app, slug, current, profile="personal", ptype="work"):
    with app.db.raw_tx() as conn:
        return conn.execute(
            """insert into memory_pages (account, profile, type, slug, title, summary, current)
               values ('acct', %s, %s, %s, %s, '요약', %s) returning id""",
            (profile, ptype, slug, slug, current),
        ).fetchone()["id"]


def _use(app, eid, pid):
    with app.db.raw_tx() as conn:
        conn.execute("insert into memory_episode_marks (episode_id, outcome, page_id) values (%s,'used',%s)", (eid, pid))


def test_used_note_lifts_its_page(app):
    """페이지 요약에 없는 세부 낱말로 물어도, 그 노트를 담은 페이지가 나오고 노트 자체는 숨는다."""
    pid = _page(app, "deploy-notes", "서버 배포 절차를 정리한 페이지")
    for i in range(5):
        _page(app, f"other-{i}", f"전혀 다른 주제 {i} 점심 메뉴 기록")
    eid = ep(app, "배포 실패 코드 ZK-4471 은 헬스 체크 타임아웃", "d")
    _use(app, eid, pid)
    reindex_mod.reindex(app, "acct")
    res = search.search(app, account="acct", profiles=["personal"], include_shared=False, query="ZK-4471", top_k=3)["results"]
    assert res[0]["id"] == f"page:{pid}"
    assert all(r["id"] != f"episode:{eid}" for r in res)
    shown = search.search(app, account="acct", profiles=["personal"], include_shared=False, query="ZK-4471", top_k=3, include_evidence=True)
    assert shown["results"][0]["id"] == f"episode:{eid}"


def test_used_note_follows_merged_page_and_page_scope(app):
    old = _page(app, "old-notes", "예전 배포 메모")
    new = _page(app, "new-notes", "합쳐진 배포 메모")
    eid = ep(app, "배포 실패 코드 QW-1180 은 디스크 부족", "m")
    _use(app, eid, old)
    with app.db.raw_tx() as conn:
        conn.execute("update memory_pages set status='merged', merged_into=%s where id=%s", (new, old))
    reindex_mod.reindex(app, "acct")
    res = search.search(app, account="acct", profiles=["personal"], include_shared=False, query="QW-1180", top_k=3)["results"]
    assert res[0]["id"] == f"page:{new}"
    other_type = search.search(
        app, account="acct", profiles=["personal"], include_shared=False, query="QW-1180", top_k=3, types=["playbook"]
    )["results"]
    assert all(r["source_type"] == "page" and r["source_id"] != new for r in other_type)


def test_keyword_only_search_shows_the_page_chunk_that_holds_the_name(app, monkeypatch):
    """검색용 AI가 답하지 않으면 페이지의 어느 조각을 보일지도 글자가 닮은 정도로 고른다. 그때도 대소문자를 가리지 않아야 한다."""
    first = "환경 점검 기록: " + "서버 디스크와 메모리를 확인했다. " * 50
    second = "서비스 키는 MEMORY_SERVICE_KEY 에 둔다. " + "배포 전에 값을 다시 확인한다. " * 20
    pid = _page(app, "env", f"{first}\n{second}")  # 1,200자를 넘어 두 조각으로 나뉜다
    eid = ep(app, "환경 변수 MEMORY_SERVICE_KEY 는 서버와 같아야 한다", "k")
    _use(app, eid, pid)
    reindex_mod.reindex(app, "acct")
    real = app.embedder.embed

    def no_query_vector(texts, input_type):
        if input_type == "query":
            raise NotConfigured("검색용 AI 없음")
        return real(texts, input_type)

    monkeypatch.setattr(app.embedder, "embed", no_query_vector)
    top = search.search(app, account="acct", profiles=["personal"], include_shared=False, query="memory_service_key 환경")["results"][0]
    assert top["id"] == f"page:{pid}" and second[:40] in top["text"]


def _find(app, query, **kw):
    return search.search(app, account="acct", profiles=["personal"], include_shared=False, query=query, top_k=3, **kw)["results"]


def test_page_hit_carries_its_matching_note_as_evidence(client, app, admin_h):
    """페이지 글에서 빠진 세부값(47초)은 그 페이지로 올라온 노트가 근거로 가져온다."""
    pid = _page(app, "pay", "결제 타임아웃을 조정했다")
    for i in range(5):
        _page(app, f"other-{i}", f"전혀 다른 주제 {i} 점심 메뉴 기록")
    note = "결제 타임아웃은 3월 7일 장애 때문에 30초에서 47초로 바꿨다"
    eid = ep(app, note, "pay", at=datetime(2026, 3, 8, 9, 0, tzinfo=UTC))
    _use(app, eid, pid)
    reindex_mod.reindex(app, "acct")
    top = _find(app, "결제 타임아웃 47초")[0]
    assert top["id"] == f"page:{pid}" and "47초" not in top["text"]
    (found,) = top["evidence"]
    assert (found["id"], found["text"]) == (f"episode:{eid}", note)
    assert datetime.fromisoformat(found["date"]) == datetime(2026, 3, 8, 9, 0, tzinfo=UTC)
    # 페이지가 자기 글로 1등(두 순위 모두 맨 위 = 1.0)이어도, 그 페이지로 올라온 노트는 근거로 붙는다
    own = _find(app, "결제 타임아웃을 조정했다")[0]
    assert (own["id"], own["score"]) == (f"page:{pid}", 1.0) and [e["id"] for e in own["evidence"]] == [f"episode:{eid}"]
    # MCP 도구도 같은 결과를 그대로 준다
    call = {"name": "memory_search", "arguments": {"query": "결제 타임아웃 47초"}}
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": call}
    via_mcp = json.loads(client.post("/mcp", headers=admin_h, json=msg).json()["result"]["content"][0]["text"])
    assert via_mcp[0]["id"] == f"page:{pid}" and via_mcp[0]["evidence"][0]["text"] == note


def test_evidence_is_the_two_best_notes_and_one_clipped_chunk_per_note(app):
    """맞은 노트가 셋이어도 잘 맞은 둘만 준다. 조각이 여럿인 노트는 가장 잘 맞은 조각 하나를 300자까지만 준다."""
    pay = _page(app, "pay", "결제 타임아웃을 조정했다")
    best = ep(app, "결제 타임아웃은 3월 7일 장애 때문에 30초에서 47초로 바꿨다", "p1")
    second = ep(app, "결제 재시도는 3번까지 하고 간격은 2초다", "p2")
    unrelated = ep(app, "주말 등산 코스는 북한산 둘레길", "p3")
    for eid in (best, second, unrelated):
        _use(app, eid, pay)
    deploy = _page(app, "deploy", "배포 절차를 정리했다")
    detail = "배포 실패 코드 ZK-4471 은 헬스 체크 타임아웃 90초를 넘겼을 때 난다. "
    two_chunks = ep(app, "점심 메뉴는 김치찌개로 정했다. " * 60 + "\n" + detail * 8, "d1")  # 1,200자를 넘어 조각 둘로 나뉜다
    _use(app, two_chunks, deploy)
    reindex_mod.reindex(app, "acct")
    by_id = {r["id"]: r["evidence"] for r in _find(app, "결제 타임아웃 47초")}
    assert [e["id"] for e in by_id[f"page:{pay}"]] == [f"episode:{best}", f"episode:{second}"]
    (only,) = {r["id"]: r["evidence"] for r in _find(app, "ZK-4471 헬스 체크")}[f"page:{deploy}"]
    assert only["id"] == f"episode:{two_chunks}"
    assert only["text"].startswith(detail) and len(only["text"]) == 301 and only["text"].endswith("…")


def test_evidence_is_empty_when_the_note_itself_is_the_result(client, app, make_key):
    pid = _page(app, "pay", "결제 타임아웃을 조정했다")
    used = ep(app, "결제 타임아웃은 3월 7일 장애 때문에 30초에서 47초로 바꿨다", "u")
    _use(app, used, pid)
    free = ep(app, "결제 타임아웃 회의는 금요일 오후에 한다", "f")
    reindex_mod.reindex(app, "acct")
    default = {r["id"]: r["evidence"] for r in _find(app, "결제 타임아웃 47초")}
    assert default[f"episode:{free}"] == [] and [e["id"] for e in default[f"page:{pid}"]] == [f"episode:{used}"]
    shown = _find(app, "결제 타임아웃 47초", include_evidence=True)
    assert f"episode:{used}" in [r["id"] for r in shown] and all(r["evidence"] == [] for r in shown)
    near = _related(client, make_key(), id=f"page:{pid}").json()["results"]
    assert near and all(r["evidence"] == [] for r in near)


# ── 점수가 무엇으로 만든 값인지, 그리고 주입 기준(min_score) ──

HOME = [
    "현관 비밀번호는 분기마다 바꾼다",
    "자전거 타이어 공기압은 80psi 로 맞춘다",
    "고양이 사료는 하루 두 번 준다",
    "기타 줄은 석 달마다 간다",
    "화분 물은 일주일에 한 번 준다",
    "세탁기 필터는 매달 청소한다",
]
OFF_TOPIC = "쿠버네티스 파드 재시작 정책과 리소스 제한"


def _recall(client, key, **body):
    r = client.post("/api/memory/recall", headers=key, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _ask(app, query, top_k=5, **kw):
    return search.search(app, account="acct", profiles=["personal"], include_shared=False, query=query, top_k=top_k, **kw)


def test_results_say_what_their_score_is_made_of(client, app, make_key):
    """기준(min_score)이 없으면 아무것도 거르지 않는다. 점수와 순서는 그대로이고, 그 점수가 무엇인지와 판정의 근거가 함께 온다."""
    ids = [ep(app, t, f"h{i}") for i, t in enumerate(HOME)]
    got = _recall(client, make_key(), query="자전거 타이어 공기압은 얼마지", top_k=5)["results"]
    assert [r["score"] for r in got] == [1.0, 0.6559, 0.6455, 0.6354, 0.6256]  # 순위로 만든 값: 무관한 기억도 0.5를 넘는다
    assert got[0]["id"] == f"episode:{ids[1]}" and {r["score_kind"] for r in got} == {"rank"}
    assert [(r["keyword_hits"], r["keyword_terms"]) for r in got] == [(3, 4), (0, 4), (0, 4), (0, 4), (0, 4)]
    near = [r["similarity"] for r in got]
    assert near == sorted(near, reverse=True) and near[0] > 0.5 > near[1]  # 뜻이 가까운 정도는 맞는 기억만 높다


def test_min_score_without_a_reranker_passes_only_memories_whose_words_match(client, app, make_key):
    """재정렬 모델이 없으면 점수는 순위 값이라 기준과 견줄 수 없다. 질문의 낱말이 글에 들어 있는 기억만 통과한다."""
    ids = [ep(app, t, f"h{i}") for i, t in enumerate(HOME)]
    k = make_key()

    def passed(query, **body):
        return [r["id"] for r in _recall(client, k, query=query, top_k=5, **body)["results"]]

    for bar in (0.5, 0.6):  # 질문마다 찾는 훅, 막혔을 때 찾는 훅
        assert passed(OFF_TOPIC, min_score=bar) == []
    assert passed("자전거 타이어 공기압은 얼마지", min_score=0.5) == [f"episode:{ids[1]}"]
    assert passed("타이어 공기압이 몇이지", min_score=0.5) == [f"episode:{ids[1]}"]  # 조사가 달라도 같은 낱말이다
    assert passed("고양이 장난감을 추천해 줘", min_score=0.5) == []  # 낱말 하나만 겹친 것은 넣지 않는다
    # gate="score"는 옛 규칙이다: 순위 값을 숫자로 견줘 무관한 기억 5개가 다 통과한다
    old = _recall(client, k, query=OFF_TOPIC, top_k=5, min_score=0.5, gate="score")["results"]
    assert [r["score"] for r in old] == [0.6667, 0.6559, 0.6455, 0.6354, 0.6256]
    assert client.post("/api/memory/recall", headers=k, json={"query": OFF_TOPIC, "gate": "nope"}).status_code == 422


def test_a_long_question_is_judged_by_the_words_after_its_opening(client, app, make_key):
    """질문 앞에 군말이 붙어도 뒤에 나오는 낱말로 판정한다. 후보 검색은 앞 낱말 8개만 쓰지만, 판정은 64개까지 본다."""
    ids = [ep(app, t, f"h{i}") for i, t in enumerate(HOME)]
    k = make_key()
    opening = "음 그러니까 내가 지금 궁금한 것은 예전에 우리가 정해 둔 이야기인데"  # 두 글자 이상인 낱말이 9개다
    got = _recall(client, k, query=f"{opening} 자전거 타이어 공기압은 얼마지", top_k=5, min_score=0.5)["results"]
    assert [(r["id"], r["keyword_hits"], r["keyword_terms"]) for r in got] == [(f"episode:{ids[1]}", 3, 13)]
    assert _recall(client, k, query=f"{opening} {OFF_TOPIC}", top_k=5, min_score=0.5)["results"] == []
    # 64개 밖의 낱말은 세지 않는다
    endless = " ".join(f"군말{i}" for i in range(70))
    far = _recall(client, k, query=f"{endless} 자전거 타이어 공기압은 얼마지", top_k=5)["results"]
    assert {(r["keyword_hits"], r["keyword_terms"]) for r in far} == {(0, 64)}
    assert _recall(client, k, query=f"{endless} 자전거 타이어 공기압은 얼마지", top_k=5, min_score=0.5)["results"] == []


class _MeaningOf:
    """질문의 뜻을 다른 글의 뜻으로 읽는 검색용 모델: 뜻 검색이 무관한 기억을 앞세우는 상황을 만든다."""

    def __init__(self, real, text):
        self.real, self.text, self.model = real, text, real.model

    def embed(self, texts, input_type):
        return self.real.embed([self.text] if input_type == "query" else texts, input_type)


class _NoQueryVectors:
    """검색용 모델이 없는 서버: 질문을 벡터로 바꾸지 못한다."""

    model = "fake-bigram-1024"

    def embed(self, texts, input_type):
        raise NotConfigured("검색용 모델 없음")


def test_exact_code_passes_below_the_unrelated_memories_it_was_ranked_under(client, app, make_key, monkeypatch):
    """오류 코드로 물으면 뜻 검색은 엉뚱한 기억을 앞세운다(0.67부터). 낱말로만 걸린 정답(0.33)이 통과하고 엉뚱한 것은 빠진다."""
    for i in range(45):
        ep(app, f"점심 메뉴 기록 {i}: 김치찌개와 된장찌개", f"l{i}")
    target = ep(app, "주문 오류 코드 zz-1234 는 재고 동기화 실패다", "t")
    lunch = dataclasses.replace(app, embedder=_MeaningOf(app.embedder, "점심 메뉴 기록 김치찌개와 된장찌개"))
    monkeypatch.setitem(state.STATE, "app", lunch)
    hook = {"query": "zz-1234 가 뭐였지", "top_k": 5, "min_score": 0.5}
    old = _recall(client, make_key(), **hook, gate="score")["results"]
    assert len(old) == 5 and all("점심" in r["text"] for r in old)  # 옛 규칙: 무관한 기억 5개, 정답은 없다
    (only,) = _recall(client, make_key(name="k2"), **hook)["results"]
    assert (only["source_id"], only["score"], only["score_kind"], only["similarity"]) == (target, 0.3333, "rank", None)
    assert (only["keyword_hits"], only["keyword_terms"]) == (1, 2)


def test_keyword_only_server_passes_memories_whose_words_match(app):
    """검색용 모델이 없으면 낱말로만 찾고 점수는 0.33을 넘지 못한다. 그래도 식별자나 낱말 둘이 맞은 기억은 통과한다."""
    code = ep(app, "주문 오류 코드 zz-1234 는 재고 동기화 실패다", "a")
    two = ep(app, "결제 오류 코드 목록은 위키에 정리했다", "b")
    ep(app, "배송 오류 화면은 목록으로 보여 준다", "c")
    words_only = dataclasses.replace(app, embedder=_NoQueryVectors())
    got = _ask(words_only, "zz-1234 오류 코드", min_score=0.5)["results"]
    assert [(r["source_id"], r["score"], r["keyword_hits"]) for r in got] == [(code, 0.3333, 3), (two, 0.328, 2)]
    assert {r["similarity"] for r in got} == {None}  # 뜻으로는 찾지 못했다
    assert _ask(words_only, "zz-1234 오류 코드", min_score=0.5, gate="score")["results"] == []  # 옛 규칙으로는 하나도 못 넣었다


def test_a_name_in_the_question_passes_the_memory_that_holds_it(app):
    """오류 코드·설정 이름 같은 식별자는 낱말 하나만 맞아도 통과한다. 여럿이면 하나만 글에 있어도 되고, 생김새는 질문에 적힌 대소문자로 본다."""
    code = ep(app, "주문 오류 코드 zz-1234 는 재고 동기화 실패다", "a")
    named = ep(app, "재정렬은 VoyageReranker 가 맡는다", "b")
    ep(app, "고양이 사료는 하루 두 번 준다", "c")

    def passed(query):
        return [(r["source_id"], r["keyword_hits"], r["keyword_terms"]) for r in _ask(app, query, min_score=0.5)["results"]]

    assert passed("zz-1234 랑 xq-9931 가운데 뭐였지") == [(code, 1, 4)]
    assert passed("VoyageReranker 는 어디서 만들지") == [(named, 1, 3)]
    assert passed("voyagereranker 는 어디서 만들지") == []  # 소문자로만 적으면 평범한 낱말 하나다


def test_page_is_judged_with_the_notes_that_lifted_it(app):
    """페이지 글에는 없고 그 페이지에 들어간 노트에만 있는 낱말과 뜻도, 그 페이지를 판정하는 근거다."""
    pid = _page(app, "pay", "결제 설정을 정리한 페이지")
    eid = ep(app, "카드사 응답이 늦어 타임아웃을 47초로 늘렸다", "n")
    _use(app, eid, pid)
    reindex_mod.reindex(app, "acct")
    question = "카드사 타임아웃이 몇 초지"
    (page,) = _ask(app, question, min_score=0.5)["results"]
    assert (page["id"], page["keyword_hits"], page["keyword_terms"]) == (f"page:{pid}", 2, 3)  # 카드사, 타임아웃
    apart = {r["id"]: r for r in _ask(app, question, include_evidence=True)["results"]}  # 노트를 페이지로 올리지 않고 따로 본다
    assert apart[f"page:{pid}"]["keyword_hits"] == 0
    assert page["similarity"] == apart[f"episode:{eid}"]["similarity"] > apart[f"page:{pid}"]["similarity"]


def test_words_are_looked_for_in_the_whole_evidence_chunk(app):
    """근거로 보여 주는 글은 300자까지지만, 낱말은 그 조각의 글 전체에서 찾는다."""
    pid = _page(app, "deploy", "배포 절차를 정리했다")
    eid = ep(app, "점심 메뉴는 김치찌개로 정했다. " * 20 + "배포 실패 코드 zk-4471 은 헬스 체크 시간 초과다", "d")
    _use(app, eid, pid)
    reindex_mod.reindex(app, "acct")
    (page,) = _ask(app, "zk-4471 이 뭐였지", min_score=0.5)["results"]
    (shown,) = page["evidence"]
    assert page["id"] == f"page:{pid}" and len(shown["text"]) == 301 and "zk-4471" not in shown["text"]
    assert (page["keyword_hits"], page["keyword_terms"]) == (1, 2)


def test_min_similarity_lets_close_memories_through_without_a_word_match(app):
    """설정한 서버만: 낱말이 안 맞아도(붙여 써서 통째로 안 걸린다) 뜻이 가까우면 통과하고, 먼 기억은 걸러진다."""
    pay = [ep(app, t, f"p{i}") for i, t in enumerate(["결제 타임아웃은 30초로 정했다", "결제 타임아웃 재시도는 세 번까지 한다"])]
    for i, t in enumerate(HOME):
        ep(app, t, f"h{i}")
    question = "결제타임아웃을 몇초로"
    plain = search.search(app, account="acct", profiles=["personal"], include_shared=False, query=question, top_k=8)["results"]
    near = {r["source_id"]: r["similarity"] for r in plain}
    assert {r["keyword_hits"] for r in plain} == {0} and len(near) == 8
    assert min(near[p] for p in pay) > 0.2 > max(v for k, v in near.items() if k not in pay)
    assert _ask(app, question, min_score=0.5)["results"] == []  # 기준을 설정하지 않은 서버는 낱말이 맞은 것만
    tuned = dataclasses.replace(app, settings=app.settings.model_copy(update={"min_similarity": 0.2}))
    assert [r["source_id"] for r in _ask(tuned, question, min_score=0.5)["results"]] == pay


class _NoLength:
    """질문을 길이가 0인 벡터로 바꾸는 검색용 모델."""

    def __init__(self, real):
        self.real, self.model = real, real.model

    def embed(self, texts, input_type):
        vectors, usage = self.real.embed(texts, input_type)
        return ([[0.0] * len(v) for v in vectors], usage) if input_type == "query" else (vectors, usage)


def test_similarity_is_empty_when_the_distance_cannot_be_measured(client, app, make_key, monkeypatch):
    """길이가 0인 벡터와는 거리가 숫자로 나오지 않는다(NaN). 응답에 실을 수 없는 값이라 비워 둔다."""
    ep(app, "자전거 타이어 공기압은 80psi 로 맞춘다", "a")
    monkeypatch.setitem(state.STATE, "app", dataclasses.replace(app, embedder=_NoLength(app.embedder)))
    (only,) = _recall(client, make_key(), query="자전거 타이어 공기압")["results"]
    assert (only["similarity"], only["keyword_hits"]) == (None, 3)


class _Rated:
    """글에 든 말로 관련도를 정해 주는 가짜 재정렬 모델. 정해 주지 않은 글은 0.1."""

    def __init__(self, **rated: float):
        self.rated = rated

    def rerank(self, query, docs, top_k):
        return [(i, next((v for word, v in self.rated.items() if word in d), 0.1)) for i, d in enumerate(docs)], None


class _Late:
    """시간 한도를 넘긴 재정렬 모델: 순서를 주지 못한다."""

    def rerank(self, query, docs, top_k):
        return None, None


class _Refused:
    """부르면 실패하는 재정렬 모델."""

    def __init__(self, status: int | None):
        self.status = status

    def rerank(self, query, docs, top_k):
        raise ProviderError("Voyage", self.status, "실패")


@pytest.mark.parametrize(("status", "noted"), [(401, ["key_refused"]), (None, [])])
def test_search_goes_on_and_says_why_when_reranking_fails(app, caplog, status, noted):
    ids = [ep(app, t, f"h{i}") for i, t in enumerate(HOME)]
    out = _ask(dataclasses.replace(app, reranker=_Refused(status)), "자전거 타이어 공기압은 얼마지", min_score=0.5)
    assert out["reranked"] is False and [r["source_id"] for r in out["results"]] == [ids[1]]
    assert "rerank skipped: Voyage" in caplog.text
    with app.db.raw_tx() as c:
        rows = c.execute("delete from memory_ai_refusals where provider = 'voyage' returning reason").fetchall()
    assert [r["reason"] for r in rows] == noted  # 가끔 늦는 것은 회사 상태로 적지 않는다


def test_reranked_scores_are_gated_by_the_number_and_rank_scores_by_words(app):
    ids = [ep(app, t, f"h{i}") for i, t in enumerate(HOME)]
    question = "자전거 타이어 공기압은 얼마지"
    # 재정렬 모델의 점수는 관련도다: 낱말이 안 맞아도 0.5 이상이면 통과하고, 낱말이 다 맞아도 낮으면 빠진다
    rated = _ask(dataclasses.replace(app, reranker=_Rated(고양이=0.9, 자전거=0.2)), question, min_score=0.5)
    assert rated["reranked"] is True
    assert [(r["source_id"], r["score"], r["score_kind"], r["keyword_hits"]) for r in rated["results"]] == [(ids[2], 0.9, "rerank", 0)]
    # 시간 안에 답하지 못하면 점수는 순위 값이다: 낱말이 맞은 기억만 통과한다
    late = _ask(dataclasses.replace(app, reranker=_Late()), question, min_score=0.5)
    assert late["reranked"] is False
    assert [(r["source_id"], r["score"], r["score_kind"]) for r in late["results"]] == [(ids[1], 1.0, "rank")]


def test_results_past_the_reranked_head_keep_rank_scores(app):
    """재정렬 모델에는 위쪽 몇 개만 넘긴다. 넘기지 않은 뒤쪽의 점수는 순위 값인데, 재정렬된 것의 가장 낮은 점수 아래로 눌린다."""
    ep(app, "자전거 타이어 공기압 측정기는 현관 서랍에 있다", "a")
    ep(app, "자전거 타이어 공기압은 80psi 로 맞춘다", "b")
    ep(app, "고양이 사료는 하루 두 번 준다", "c")
    head_of_one = app.settings.model_copy(update={"rerank_candidates": 1})
    one = dataclasses.replace(app, reranker=_Rated(자전거=0.2), settings=head_of_one)
    plain = _ask(one, "자전거 타이어 공기압")["results"]
    assert [(r["score_kind"], r["score"], r["keyword_hits"]) for r in plain] == [("rerank", 0.2, 3), ("rank", 0.2, 3), ("rank", 0.2, 0)]
    # 재정렬 모델이 답한 요청은 뒤쪽까지 숫자로만 거른다: 낱말이 다 맞은 둘째도, 재정렬된 것이 기준에 못 미치면 빠진다
    assert _ask(one, "자전거 타이어 공기압", min_score=0.5)["results"] == []


def _long_note(app, key="long", **at):
    """1,200자 조각 넷으로 나뉘는 노트. 둘째와 넷째 조각에 자전거 이야기가 있다."""
    filler = "점심 메뉴와 날씨를 길게 적은 줄이다. " * 45
    parts = [f"첫머리 {filler}", f"자전거 앞바퀴는 80psi 다. {filler}", f"가운데 {filler}", f"자전거 뒷바퀴는 90psi 다. {filler}"]
    return ep(app, "\n".join(parts), key, **at)


def test_a_long_note_shows_every_piece_that_answers(app):
    """긴 노트는 맞는 조각을 원문 순서로 이어 준다. 한 조각만 주면 노트를 찾고도 답이 든 줄을 놓친다."""
    note = _long_note(app)
    short = ep(app, "고양이 사료는 하루 두 번 준다", "cat")
    rated = dataclasses.replace(app, reranker=_Rated(뒷바퀴=0.9, 앞바퀴=0.8, 고양이=0.3))
    long, cat = _ask(rated, "자전거 바퀴 공기압 psi", top_k=3)["results"]
    assert (long["source_id"], long["score"]) == (note, 0.9)
    front, back = long["text"].split("\n…\n")
    assert front.startswith("자전거 앞바퀴") and back.startswith("자전거 뒷바퀴")
    assert (cat["source_id"], cat["text"]) == (short, "고양이 사료는 하루 두 번 준다")  # 짧은 노트는 그대로다


def test_pieces_of_a_long_note_count_toward_top_k(app):
    """top_k는 꺼내는 조각의 수다: 긴 노트가 섞여도 에이전트가 받는 글이 그만큼을 넘지 않는다."""
    _long_note(app)
    ep(app, "고양이 사료는 하루 두 번 준다", "cat")
    rated = dataclasses.replace(app, reranker=_Rated(뒷바퀴=0.9, 앞바퀴=0.8, 고양이=0.3))
    (one,) = _ask(rated, "자전거 바퀴 공기압 psi", top_k=1)["results"]
    assert "뒷바퀴" in one["text"] and "앞바퀴" not in one["text"]
    (two,) = _ask(rated, "자전거 바퀴 공기압 psi", top_k=2)["results"]
    assert "뒷바퀴" in two["text"] and "앞바퀴" in two["text"]


def test_a_piece_below_min_score_is_not_attached(app):
    _long_note(app)
    rated = dataclasses.replace(app, reranker=_Rated(뒷바퀴=0.9, 앞바퀴=0.4))
    (only,) = _ask(rated, "자전거 바퀴 공기압 psi", top_k=5, min_score=0.5)["results"]
    assert "뒷바퀴" in only["text"] and "앞바퀴" not in only["text"]


def test_a_reranked_request_is_gated_by_the_number_alone(app):
    """재정렬 모델이 답했으면 낱말 규칙을 쓰지 않는다. 낱말이 맞아도 관련도가 낮은 것과 재정렬에 넘기지 않은 뒤쪽 것은 들어오지 않는다."""
    close = ep(app, "자전거 타이어 공기압은 80psi 로 맞춘다", "a", repo="bike")
    ep(app, "자전거 타이어 공기압 측정기는 현관 서랍에 있다", "b", repo="bike")  # 낱말은 다 맞지만 관련도 0.2
    ep(app, "자전거 타이어 공기압 펌프는 베란다에 둔다", "c")  # 낱말은 다 맞지만 셋째라 재정렬에 넘기지 않는다
    head_of_two = app.settings.model_copy(update={"rerank_candidates": 2})
    rated = dataclasses.replace(app, reranker=_Rated(맞춘다=0.9, 측정기=0.2), settings=head_of_two)
    seen = _ask(rated, "자전거 타이어 공기압", repo="bike")["results"]
    assert [(r["score_kind"], r["keyword_hits"]) for r in seen] == [("rerank", 3), ("rerank", 3), ("rank", 3)]
    auto = _ask(rated, "자전거 타이어 공기압", repo="bike", min_score=0.5)
    assert auto["reranked"] is True
    assert [(r["source_id"], r["score_kind"], r["keyword_hits"], r["keyword_terms"]) for r in auto["results"]] == [(close, "rerank", 3, 3)]
    assert auto["results"] == _ask(rated, "자전거 타이어 공기압", repo="bike", min_score=0.5, gate="score")["results"]


def test_related_scores_are_similarities(client, app, make_key):
    a = ep(app, "메인 서버 배포는 deploy.sh 스크립트로 한다", "d1")
    b = ep(app, "메인 서버 배포 스크립트 deploy.sh 는 CI 뒤에 돈다", "d2")
    (top, *_) = _related(client, make_key(), id=f"episode:{a}", top_k=3).json()["results"]
    assert (top["id"], top["score_kind"], top["similarity"]) == (f"episode:{b}", "similarity", top["score"])
    assert (top["keyword_hits"], top["keyword_terms"]) == (0, 0)  # 질문이 없으니 견줄 낱말도 없다


def test_words_match_across_korean_endings():
    """낱말 견주기: 글에 그대로 없으면 끝 한두 글자(조사·어미)를 뗀 것으로 본다. 2자는 남아야 하고, 같은 모양으로 맞은 낱말은 한 번만 센다."""
    text = "결제 타임아웃은 30초로 정했다. 새 화면 설계는 다음 주에 한다"
    cases = [
        (["타임아웃은"], 1),  # 그대로 들어 있다
        (["타임아웃이"], 1),  # "타임아웃"으로 맞는다
        (["타임아웃이라는"], 0),  # 세 글자를 떼어야 맞는 것은 보지 않는다
        (["화면을", "화면과"], 1),  # 둘 다 "화면"으로 맞았다
        (["화면을", "설계가"], 2),
        (["주문"], 0),  # "주"만 남는 것으로는 견주지 않는다 (글에 "주에"가 있어도)
        (["결제", "타임아웃이", "초지"], 2),  # "결제 타임아웃이 몇 초지?"
    ]
    assert [gate.word_hits(terms, text) for terms, _ in cases] == [n for _, n in cases]
    # 떼는 것은 한글뿐이다. 영어 낱말은 두 글자만 남겨도 아무 글에나 맞는다 (the → th)
    english = "when did this thread about a timeout start"
    cases = [
        (["the"], 0),  # "th"는 this, thread 에 있지만 그것으로 견주지 않는다
        (["what"], 0),  # "wh"
        (["timeouts"], 0),
        (["timeout이"], 1),  # 영어 낱말에 붙은 한글 조사는 뗀다
        (["thread는", "thread가"], 1),
        (["start"], 1),
    ]
    assert [gate.word_hits(terms, english) for terms, _ in cases] == [n for _, n in cases]


def test_gate_reads_the_first_64_words_of_the_question():
    """판정에 쓰는 낱말: 질문에 적힌 순서로, 소문자, 두 글자 이상, 겹치지 않게 64개까지. 식별자 몸통도 그 안에서만 뽑는다."""
    written = ["서버", "가", "서버", "XQ-9931은", *(f"낱말{i}" for i in range(70)), "zz-1234"]
    asked = gate.question_of(written)
    assert asked.words[:4] == ("서버", "xq-9931은", "낱말0", "낱말1") and len(asked.words) == 64 == gate.QUESTION_WORDS
    assert asked.cores == ("xq-9931",)  # 64개 밖의 zz-1234 는 보지 않는다


def test_identifier_cores_are_the_ascii_names_in_a_word():
    """식별자 몸통: 오류 코드·설정 이름·파일 경로처럼 생긴 ASCII 부분. 뒤에 붙은 조사는 떼고, 숫자뿐인 것과 평범한 낱말은 아니다."""
    named = {
        "zz-1234": ["zz-1234"],
        "XQ-9931": ["xq-9931"],
        "MEMORY_SERVICE_KEY": ["memory_service_key"],
        "HOMELAB_BACKUP_KEEP_DAYS는": ["homelab_backup_keep_days"],
        "VoyageReranker": ["voyagereranker"],
        "docker-compose": ["docker-compose"],
        "search/service.py": ["search/service.py"],
    }
    plain = ["docker", "API", "8080", "2026", "2026-12-27", "서버", "47초", "v2"]
    assert {word: gate.identifier_cores(word) for word in named} == named
    assert [word for word in plain if gate.identifier_cores(word)] == []


def _row(kind="rank", score=0.66, similarity=None, hits=0, terms=3):
    return {"score": score, "score_kind": kind, "similarity": similarity, "keyword_hits": hits, "keyword_terms": terms}


def test_gate_rules():
    cases = [
        (_row(), {"min_score": 0.0}, True),  # 기준이 없으면 다 통과한다
        (_row(score=0.66), {}, False),  # 순위 값은 높아도 근거가 없으면 빠진다
        (_row(score=0.33, hits=2, terms=6), {}, True),  # 낱말 둘, 질문 낱말의 3분의 1
        (_row(score=0.33, hits=2, terms=7), {}, False),  # 3분의 1이 안 된다
        (_row(score=0.33, hits=3, terms=8), {}, True),
        (_row(score=0.33, hits=3, terms=40), {}, True),  # 긴 질문은 군말이 많다: 낱말이 8개를 넘어도 셋이 맞으면 된다
        (_row(score=0.33, hits=2, terms=40), {}, False),
        (_row(score=0.33, hits=1, terms=1), {}, False),  # 낱말 하나는 우연히도 겹친다
        (_row(score=0.33, hits=0, terms=8), {"identifier_hit": True}, True),  # 질문의 오류 코드가 글에 있다
        (_row(similarity=0.41), {"min_similarity": 0.4}, True),
        (_row(similarity=0.39), {"min_similarity": 0.4}, False),
        (_row(similarity=0.99), {}, False),  # 기준을 설정하지 않은 서버
        (_row(similarity=None), {"min_similarity": 0.0}, False),  # 뜻 검색 후보가 아니었다
        (_row(kind="rerank", score=0.5), {}, True),
        (_row(kind="rerank", score=0.49, hits=3), {"identifier_hit": True}, False),  # 관련도는 숫자로만 견준다
        (_row(kind="rerank", score=0.49, similarity=0.99), {"min_similarity": 0.1}, False),
        (_row(score=0.66), {"gate": "score"}, True),  # 옛 규칙: 순위 값도 숫자로
        (_row(score=0.33, hits=3), {"gate": "score"}, False),
    ]
    for row, rule, expected in cases:
        assert gate.passes(row, **{"min_score": 0.5, **rule}) is expected, (row, rule)


# ── 한 원본(페이지·노트)은 후보 목록에서 자리를 하나만 쓴다 ──


def _crowded_page(app, slug, ptype="work"):
    """질문 "캐시 만료 시간"과 가까운 노트 60개가 들어간 페이지."""
    pid = _page(app, slug, "릴리스 전에 캐시 만료 시간을 점검한 기록", ptype=ptype)
    for i in range(60):
        _use(app, ep(app, f"캐시 만료 시간 점검 {i}: 캐시 만료 시간을 다시 확인했다", f"{slug}{i}"), pid)
    return pid


def test_a_page_with_many_notes_leaves_room_for_other_memories(app):
    """한 페이지에 들어간 노트 60개가 모두 질문과 가까워도, 질문에 맞는 다른 페이지와 노트가 결과에 함께 나온다."""
    crowded = _crowded_page(app, "cache-checks")
    cdn = _page(app, "cdn", "CDN 설정을 정리한 페이지")
    _use(app, ep(app, "CDN 캐시 만료 시간은 10분으로 정했다", "cdn"), cdn)
    loose = ep(app, "검색 캐시 만료 시간은 아직 정하지 않았다", "loose")  # 어느 페이지에도 들어가지 않은 노트
    reindex_mod.reindex(app, "acct")
    got = _ask(app, "캐시 만료 시간")["results"]
    assert [r["id"] for r in got] == [f"page:{crowded}", f"episode:{loose}", f"page:{cdn}"]
    # 노트 60개는 자리를 하나만 쓴다: 그 뒤의 둘은 뜻 목록과 낱말 목록에서 2등과 3등이다 (61등 뒤가 아니다)
    assert [r["score"] for r in got] == [1.0, 0.9787, 0.9735]


def test_notes_of_a_page_outside_the_asked_types_take_no_room(app):
    """종류로 걸러져 보이지 않는 페이지에 들어간 노트는 결과가 될 수 없다. 그런 노트 60개가 질문과 가까워도 보이는 페이지를 밀어내지 않는다."""
    _crowded_page(app, "cache-checks", ptype="work")
    cdn = _page(app, "cdn", "CDN 캐시 만료 시간은 10분으로 정했다", ptype="playbook")
    reindex_mod.reindex(app, "acct")
    got = _ask(app, "캐시 만료 시간", types=["playbook"])["results"]
    assert [(r["id"], r["score"]) for r in got] == [(f"page:{cdn}", 1.0)]  # 두 목록 모두 1등


def test_evidence_of_a_page_with_many_notes_is_still_the_two_best(app):
    """한 페이지로 올라온 노트들은 등수가 같다. 근거는 그 가운데 질문에 가장 잘 맞은 둘이다: 먼저 적은(번호가 작은) 노트가 아니다."""
    pay = _page(app, "pay", "결제 설정을 정리한 페이지")
    for i in range(30):
        _use(app, ep(app, f"결제 점검 기록 {i}: 결제 화면을 다시 확인했다", f"n{i}"), pay)
    best = ep(app, "결제 타임아웃은 47초로 바꿨다", "best")
    second = ep(app, "결제 타임아웃 재시도는 3번까지 하고 간격은 2초다", "second")
    for eid in (best, second):
        _use(app, eid, pay)
    reindex_mod.reindex(app, "acct")
    (page,) = _find(app, "결제 타임아웃 47초")
    assert page["id"] == f"page:{pay}"
    assert [e["id"] for e in page["evidence"]] == [f"episode:{best}", f"episode:{second}"]


def test_a_long_note_shows_the_chunk_that_matched_best(app):
    """조각이 여럿인 노트는 조각마다 등수가 같다. 결과에 보이는 글은 그 가운데 질문에 가장 잘 맞은 조각이다 (첫 조각이 아니다)."""
    detail = "배포 실패 코드 ZK-4471 은 헬스 체크 타임아웃 90초를 넘겼을 때 난다. "
    eid = ep(app, "배포 회의록: " + "배포 일정과 담당자를 정했다. " * 60 + "\n" + detail * 8, "d1")  # 1,200자를 넘어 조각 둘로 나뉜다
    (only,) = _find(app, "배포 실패 코드 ZK-4471")
    assert only["id"] == f"episode:{eid}" and only["text"].startswith(detail)


def test_memories_of_one_chunk_each_rank_as_they_did_per_chunk(app):
    """조각마다 원본이 다르면 등수는 조각 순서 그대로다. 아래 순서와 점수는 등수를 조각마다 매기던 코드로 뽑은 값이다."""
    heads = ["결제 타임아웃은 얼마로 정했지", "결제 타임아웃은 얼마로 할까", "결제 타임아웃은 30초다", "결제 화면을 고쳤다"]
    extra = "가격 배송 쿠폰 회원 주문 환불 포인트 리뷰 배너 달력 지도".split()
    # 노트 44개: 질문 낱말이 4 · 3 · 2 · 1개 든 글머리에 군말을 1~11개 붙였다. 뜻이 가까운 순서와 낱말이 맞은 순서가 다르고,
    # 가까운 정도가 똑같은 것은 없다. 페이지 둘까지 조각 46개가 모두 다른 원본이라, 목록마다 40개에서 끊긴다
    name: dict[str, int | str] = {}
    for i in range(44):
        name[f"episode:{ep(app, f'{heads[i % 4]} ({" ".join(extra[: i // 4 + 1])})', f'n{i}')}"] = i
    name[f"page:{_page(app, 'pay-guide', '결제 타임아웃을 조정하는 방법')}"] = "pay-guide"
    name[f"page:{_page(app, 'lunch', '점심 메뉴 기록')}"] = "lunch"
    reindex_mod.reindex(app, "acct")
    found = search.search(app, account="acct", profiles=["personal"], include_shared=False, query=heads[0], top_k=60)
    assert [(name[r["id"]], r["score"]) for r in found["results"]] == [
        *[(0, 1.0), (4, 0.9839), (8, 0.9683), (12, 0.9531), (16, 0.9385), (20, 0.915), (1, 0.8986), (24, 0.8929), (28, 0.88)],
        *[(5, 0.8766), (36, 0.8553), (32, 0.8518), (9, 0.8475), (40, 0.8359), (13, 0.8133), (17, 0.8026), (21, 0.7922)],
        *[(25, 0.7755), (2, 0.7663), (29, 0.7594), (37, 0.7594), (41, 0.7439), (33, 0.7383), (6, 0.732), (10, 0.7176)],
        *[(14, 0.7093), (18, 0.7011), (22, 0.6932), (26, 0.6854), (38, 0.6729), (30, 0.668), (42, 0.6655), (34, 0.6607)],
        *[("pay-guide", 0.6489), (3, 0.6421), (7, 0.6354), (11, 0.6204), (15, 0.6141)],
        *[(39, 0.4192), (43, 0.415)],  # 뜻 목록에만 든 것
        *[(19, 0.2054), (23, 0.2033)],  # 낱말 목록에만 든 것
    ]
    # 뜻 목록의 40개 안에 들지 못한 것은 뜻이 가까운 정도를 싣지 않는다 (가져온 조각에는 있었어도)
    assert [r["similarity"] for r in found["results"][-4:]] == [0.1545, 0.1494, None, None]


def test_equally_close_memories_rank_in_the_order_they_were_written(app):
    """질문과 가까운 정도가 똑같은 기억끼리는 먼저 적은 것(조각 번호가 작은 것)이 앞 등수다. DB가 줄을 돌려준 순서에 맡기지 않는다."""
    target = ep(app, "결제 타임아웃은 30초로 정했다", "t")
    # 글이 글자까지 같은 노트들이다: 벡터가 같으므로 질문과의 거리가 어느 기계에서나 똑같고, 맞은 낱말 수와 글자가 닮은 정도도 똑같다.
    # (글이 조금 다르면 계산으로는 같은 거리도 소수점 끝자리가 기계마다 달라져, 그 끝자리가 순서를 정한다.)
    # 사이사이에 다른 글을 섞어 둔다: 줄을 세우지 않으면 DB가 이 글들을 적은 순서와 다르게 돌려준다
    same = []
    for i in range(9):
        ep(app, f"점심 메뉴 기록 {i}: 김치찌개와 된장찌개", f"l{i}")
        ep(app, f"결제 화면 점검 기록 {i}", f"p{i}")  # 낱말 하나(결제)는 맞지만 덜 닮은 글
        same.append(ep(app, "알림 타임아웃은 30초로 정했다", f"s{i}"))
    reindex_mod.reindex(app, "acct")
    question = "결제 타임아웃은 얼마로 정했지"
    found = search.search(app, account="acct", profiles=["personal"], include_shared=False, query=question, top_k=10)["results"]
    assert [r["source_id"] for r in found] == [target, *same]
    assert len({r["similarity"] for r in found[1:]}) == 1
    assert [r["score"] for r in found] == [1.0, 0.9839, 0.9683, 0.9531, 0.9385, 0.9242, 0.9104, 0.8971, 0.8841, 0.8714]


class _LooseOrder:
    """거리 순서가 조금 어긋난 줄을 주는 DB. 조각이 많으면 HNSW 색인이 그렇게 준다 (hnsw.iterative_scan = relaxed_order)."""

    def __init__(self, rows):
        self.rows = rows

    def execute(self, statement):
        return self

    def mappings(self):
        return self

    def all(self):
        return self.rows


def test_meaning_candidates_are_put_back_in_distance_order():
    """색인이 준 순서를 그대로 믿지 않는다: 가까운 순서로 다시 세우고, 거리가 같으면 조각 번호 순, 거리를 잴 수 없는 것은 맨 뒤다."""
    loose = [{"id": chunk, "d": d} for chunk, d in ((5, 0.2), (9, 0.1), (4, 0.3), (7, float("nan")), (2, 0.3), (1, 0.25))]
    put_back = candidates.nearest(_LooseOrder(loose), [], [0.0] * 1024, "fake-bigram-1024")
    assert [row["id"] for row in put_back] == [9, 5, 1, 2, 4, 7]


def test_a_chunk_whose_distance_cannot_be_measured_comes_last_by_meaning(app):
    """벡터의 길이가 0인 조각은 질문과의 거리가 숫자가 아니다(NaN). 뜻 목록에서 맨 뒤에 두고, 다른 조각의 등수는 그대로다."""
    blank = ep(app, "자전거 타이어 공기압 측정기는 현관 서랍에 있다", "a")
    close = ep(app, "자전거 타이어 공기압은 80psi 로 맞춘다", "b")
    ep(app, "고양이 사료는 하루 두 번 준다", "c")
    with app.db.raw_tx() as conn:
        conn.execute("update memory_chunks set embedding = array_fill(0, array[1024])::vector where source_id = %s", (blank,))
    first, *rest = _ask(app, "자전거 타이어 공기압은")["results"]
    assert (first["source_id"], first["score"]) == (close, 1.0)  # 두 목록 모두 1등
    assert {r["source_id"]: r["similarity"] for r in rest}[blank] is None


def test_a_source_takes_one_place_however_many_of_its_chunks_match():
    """등수 = 앞에 나온 다른 원본의 수 + 1. 원본이 없는 조각은 건너뛰고, 원본이 정한 수를 넘으려는 조각에서 멈춘다."""
    page, note, other, both = ("page", 1), ("episode", 2), ("episode", 3), ("page", 4)
    sources = {
        **{chunk: frozenset({page}) for chunk in (10, 11, 12, 14)},
        13: frozenset({note}),
        15: frozenset({other}),
        16: frozenset(),  # 보이지 않는 페이지에만 들어간 노트
        17: frozenset({page, both}),  # 두 페이지에 들어간 노트
    }

    def placed(order, **limit):
        return [(p.row["id"], p.rank) for p in candidates.place([{"id": chunk} for chunk in order], sources, **limit)]

    # 한 페이지의 조각이 셋 이어져도 다음 원본은 2등이다. 2등 뒤에 다시 나온 그 페이지의 조각도 2등이다
    assert placed([10, 11, 16, 12, 13, 14, 15]) == [(10, 1), (11, 1), (12, 1), (13, 2), (14, 2), (15, 3)]
    assert placed([13, 17, 10, 15]) == [(13, 1), (17, 2), (10, 3), (15, 4)]  # 17번은 원본 둘을 한꺼번에 들인다
    # 원본 둘까지: 셋째 원본을 들이려는 조각에서 멈춘다. 그 앞의 조각은 같은 원본의 것까지 모두 남는다
    assert placed([10, 13, 11, 15, 14], limit=2) == [(10, 1), (13, 2), (11, 2)]
    assert placed([10, 17, 13, 11], limit=2) == [(10, 1), (17, 1)]
    assert candidates.CANDIDATES == 40
