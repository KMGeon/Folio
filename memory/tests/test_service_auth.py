"""서비스 키 방식 (CONTRACTS §2): server가 인증하고 X-Folio-* 머리글로 Principal을 넘긴다."""

from __future__ import annotations

SVC = {"X-Folio-Service-Key": "service-test-key"}  # allow-secret


def _svc(**extra):
    return {**SVC, **{f"X-Folio-{k.replace('_', '-').title()}": v for k, v in extra.items()}}


def test_right_key_builds_principal(client):
    h = _svc(account="acct2", agent="claude-code", inject_briefs="1")
    r = client.post("/api/memory/episodes", json={"body": "서비스 키로 쓴 노트", "idempotency_key": "s1", "profile": "work"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["profile"] == "work"
    # 다른 계정(acct)의 키로는 안 보인다 → account가 머리글에서 왔다
    rows = client.get("/api/memory/episodes", headers=h).json()["episodes"]
    assert [e["body"] for e in rows] == ["서비스 키로 쓴 노트"]
    assert rows[0]["agent"] == "claude-code"
    assert client.get("/api/memory/brief", headers=h).json() == {"shared": "", "agent": "claude-code", "agent_body": "", "agent_version": 0}


def test_profile_lock_header(client):
    h = _svc(account="acct2", profile_lock="work")
    r = client.post("/api/memory/episodes", json={"body": "잠긴 토큰", "idempotency_key": "s2", "profile": "personal"}, headers=h)
    assert r.json()["profile"] == "work"
    assert client.get("/api/memory/episodes?profile=personal", headers=h).status_code == 403


def test_admin_header_only_with_service_key(client):
    assert client.get("/api/memory/cards", headers=_svc(account="acct2")).status_code == 403
    assert client.get("/api/memory/cards", headers=_svc(account="acct2", admin="1")).status_code == 200


def test_wrong_service_key_401(client, make_key):
    h = {**make_key(), "X-Folio-Service-Key": "nope", "X-Folio-Account": "acct2"}
    # 맞는 API 키가 같이 와도 서비스 키가 틀리면 401 (섞어서 통과시키지 않는다)
    assert client.get("/api/memory/episodes", headers=h).status_code == 401


def test_missing_account_401(client):
    assert client.get("/api/memory/episodes", headers=SVC).status_code == 401
    assert client.get("/api/memory/episodes", headers={**SVC, "X-Folio-Account": "  "}).status_code == 401


def test_bad_profile_lock_401(client):
    assert client.get("/api/memory/episodes", headers=_svc(account="acct2", profile_lock="Bad Lock")).status_code == 401


def test_folio_headers_ignored_without_service_key(client, make_key):
    key = make_key()
    h = {**key, "X-Folio-Account": "acct2", "X-Folio-Admin": "1", "X-Folio-Profile-Lock": "work"}
    r = client.post("/api/memory/episodes", json={"body": "키 주인 계정", "idempotency_key": "s3", "profile": "personal"}, headers=h)
    assert r.json()["profile"] == "personal"  # 잠금 머리글 무시
    assert client.get("/api/memory/cards", headers=h).status_code == 403  # 관리자 머리글 무시
    # 계정 머리글 무시: acct2로는 안 보이고 키 주인(acct)에게 있다
    assert client.get("/api/memory/episodes", headers=_svc(account="acct2")).json()["episodes"] == []
    assert len(client.get("/api/memory/episodes", headers=key).json()["episodes"]) == 1
    # 머리글만 있고 키가 없으면 401
    assert client.get("/api/memory/episodes", headers={"X-Folio-Account": "acct"}).status_code == 401


def test_service_key_unset_rejects(client, app, monkeypatch):
    import dataclasses

    from folio_memory_server.shared import state

    monkeypatch.setitem(state.STATE, "app", dataclasses.replace(app, settings=app.settings.model_copy(update={"service_key": None})))
    assert client.get("/api/memory/episodes", headers=_svc(account="acct2")).status_code == 401
    assert client.get("/api/memory/episodes", headers={**SVC, "X-Folio-Account": "acct2"}).status_code == 401
