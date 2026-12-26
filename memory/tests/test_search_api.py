import json
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import insert

from folio_memory_server.db.models import UsageRow
from folio_memory_server.ingest import episodes
from folio_memory_server.providers.base import NotConfigured
from folio_memory_server.search import reindex as reindex_mod
from folio_memory_server.search import service as search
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
    assert by_keyword("deploy_health_url") == [("episode", brief), ("episode", wordy)]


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
    """에이전트 토큰(관리자 계정이어도)은 자기 칸만 고친다. 공용·남의 칸은 사람(에이전트 이름 없는 세션)만."""
    person, macbook, macmini = _service(), _service("macbook"), _service("macmini", admin=False)

    def put(h, scope, body, base=None):
        return client.put("/api/memory/brief", headers=h, json={"scope": scope, "body": body, "base_version": base})

    assert put(person, "shared", "사용자님").json()["status"] == "applied"
    assert put(macbook, "shared", "몰래 고침").status_code == 403
    assert put(macbook, "macmini", "남의 칸").status_code == 403
    assert put(macmini, "macmini", "맥미니는 ~/geon-lab 아래").json() == {"status": "applied", "brief_version": 1}
    assert put(macbook, "macbook", "orca 워크트리", 0).json()["brief_version"] == 1
    assert put(macbook, "macbook", "옛 판을 보고 고침", 0).json() == {"status": "stale"}  # 그사이 바뀜 → 덮어쓰지 않는다

    # 칸 목록: 브리프를 받아 간 에이전트 칸이 생긴다 (memory는 server 토큰 목록을 모른다)
    assert client.get("/api/memory/brief", headers=_service("hermes", admin=False)).json()["agent_body"] == ""
    listed = {s["scope"]: s for s in client.get("/api/memory/briefs", headers=person).json()["scopes"]}
    assert list(listed) == ["shared", "hermes", "macbook", "macmini"]
    assert (listed["shared"]["edited_by"], listed["macbook"]["edited_by"], listed["hermes"]["edited_by"]) == ("person", "macbook", None)
    got = client.get("/api/memory/brief", headers=macbook).json()
    assert got == {"shared": "사용자님", "agent": "macbook", "agent_body": "orca 워크트리", "agent_version": 1}
    with app.db.raw_tx() as conn:
        assert conn.execute("select body from memory_briefs where scope='shared' order by version desc").fetchone()["body"] == "사용자님"


def test_mcp_brief_update_own_scope(client, app):
    h = _service("macbook")

    def call(name, args):
        msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        return client.post("/mcp", headers=h, json=msg).json()["result"]

    names = [
        t["name"]
        for t in client.post("/mcp", headers=h, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).json()["result"]["tools"]
    ]
    assert {"memory_brief", "memory_brief_update"} <= set(names)
    first = json.loads(call("memory_brief", {})["content"][0]["text"])
    assert (first["agent"], first["agent_version"]) == ("macbook", 0)
    ok = call("memory_brief_update", {"body": "- 브라우저는 Aside", "base_version": 0})
    assert not ok["isError"] and json.loads(ok["content"][0]["text"])["scope"] == "macbook"
    stale = call("memory_brief_update", {"body": "옛 판", "base_version": 0})
    assert stale["isError"] and "다시 읽고" in stale["content"][0]["text"]
    assert json.loads(call("memory_brief", {})["content"][0]["text"])["agent_body"] == "- 브라우저는 Aside"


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
    a = ep(app, "오라클 서버 배포는 deploy.sh 스크립트로 한다", "d1")
    b = ep(app, "오라클 서버 배포 스크립트 deploy.sh 는 CI 뒤에 돈다", "d2")
    ep(app, "점심 메뉴는 김치찌개와 된장찌개", "l1")
    ep(app, "오라클 서버 배포 deploy.sh 회사 쪽", "w1", profile="work")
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
                              values ('acct', 'personal', 'playbook', 'oracle-ssh', 'oracle ssh', '접속법',
                                      'ssh oracle 로 오라클 서버에 접속한다') returning id""").fetchone()["id"]
    reindex_mod.reindex(app, "acct")
    near = ep(app, "오라클 서버 ssh 접속은 ssh oracle 별칭을 쓴다", "n")
    ep(app, "주말 등산 코스는 북한산", "far")
    k = make_key()
    r = _related(client, k, type="playbook", slug="oracle-ssh", top_k=2).json()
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
    pid = _page(app, "deploy-notes", "오라클 배포 절차를 정리한 페이지")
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
