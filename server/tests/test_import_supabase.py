"""scripts/import_supabase.py: the old rows mapped into schema app, idempotently, printing counts only."""

import base64
import hashlib
import io
import json

import httpx
import pytest
import respx

from folio_server.auth.token_auth import TokenAuthenticator
from scripts import import_supabase as imp

# 가짜 웹훅 비밀값은 실행할 때 조립한다 (저장소에 키 모양 문자열을 두지 않는다).
FAKE_WEBHOOK_SECRET = "whsec_" + base64.b64encode(b"test").decode()
ACC = "11111111-1111-4111-8111-111111111111"
FRIEND = "22222222-2222-4222-8222-222222222222"
USER = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
FRIEND_USER = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
BOOK = "33333333-3333-4333-8333-333333333333"
PRINCIPLE = "44444444-4444-4444-8444-444444444444"
RAW_TOKEN = "folio_" + "Q" * 43
SECRET = "sb_secret_" + "z" * 30  # allow-secret

USERS = [
    {
        "id": USER,
        "email": "owner@example.com",
        "identities": [
            {"provider": "email", "identity_data": {"sub": USER, "email": "owner@example.com"}},
            {
                "provider": "google",
                "provider_id": "g-123",
                "identity_data": {"sub": "g-123", "email": "Owner@Example.com", "email_verified": True},
            },
        ],
    },
    {"id": FRIEND_USER, "email": "friend@example.com", "identities": []},
    {"id": "cccccccc-cccc-4ccc-8ccc-cccccccccccc", "email": "nobody@example.com", "identities": []},  # no account
]

TABLES = {
    "accounts": [
        {
            "id": ACC,
            "auth_user_id": USER,
            "handle": "mugeon",
            "role": "master",
            "created_at": "2026-10-01T00:00:00+00:00",
            "dream_auto_apply": True,
        },
        {"id": FRIEND, "auth_user_id": FRIEND_USER, "handle": "friend", "role": "member", "created_at": "2026-10-02T00:00:00+00:00"},
    ],
    "api_tokens": [
        {
            "id": "55555555-5555-4555-8555-555555555555",
            "account_id": ACC,
            "name": "laptop",
            "agent": "claude-code",
            "prefix": RAW_TOKEN[:10],
            "token_hash": hashlib.sha256(RAW_TOKEN.encode()).hexdigest(),
            "scopes": ["memory", "sessions:write"],
            "created_at": "2026-10-03T00:00:00+00:00",
            "last_used_at": None,
            "revoked_at": None,
        },
        {
            "id": "66666666-6666-4666-8666-666666666666",
            "account_id": ACC,
            "name": "old",
            "agent": None,
            "prefix": "folio_xxxx",
            "token_hash": "0" * 64,
            "created_at": "2026-10-03T00:00:00+00:00",
            "last_used_at": "2026-10-04T00:00:00+00:00",
            "revoked_at": "2026-10-05T00:00:00+00:00",
        },
    ],
    "library_docs": [
        {
            "id": PRINCIPLE,
            "account_id": ACC,
            "title": "함수는 한 가지 일만",
            "kind": "principle",
            "summary": "",
            "tags": ["코드"],
            "files": [{"name": "본문", "body": "x"}],
            "author": "",
            "reading_status": None,
            "finished_on": None,
            "source_id": BOOK,
            "source_note": "3장",
            "created_at": "2026-10-06T00:00:00+00:00",
            "updated_at": "2026-10-06T00:00:00+00:00",
        },
        {
            "id": BOOK,
            "account_id": ACC,
            "title": "클린 코드",
            "kind": "book",
            "summary": "",
            "tags": [],
            "files": [{"name": "본문", "body": "y"}],
            "author": "로버트 마틴",
            "reading_status": "done",
            "finished_on": "2026-10-01",
            "source_id": None,
            "source_note": "",
            "created_at": "2026-10-05T00:00:00+00:00",
            "updated_at": "2026-10-05T00:00:00+00:00",
        },
    ],
    "job_runs": [
        {
            "id": "77777777-7777-4777-8777-777777777777",
            "job": "mem0-backup",
            "status": "ok",
            "scheduled_for": "2026-11-19T12:15:00+00:00",
            "started_at": "2026-11-19T12:15:03+00:00",
            "finished_at": "2026-11-19T12:16:00+00:00",
            "host": "oracle",
            "attempts": 1,
            "exit_code": 0,
            "summary": "ok",
            "error": None,
        }
    ],
    "job_states": [
        {
            "job": "mem0-backup",
            "state": "ok",
            "state_since": "2026-11-01T00:00:00+00:00",
            "notified_state": "ok",
            "detail": None,
            "judged_until": "2026-11-19T12:30:00+00:00",
        }
    ],
    "job_hosts": [
        {
            "host": "oracle",
            "first_seen_at": "2026-11-01T00:00:00+00:00",
            "last_seen_at": "2026-11-19T12:30:00+00:00",
            "busy": [],
            "version": 2,
            "manifest": "abc",
            "state": "ok",
            "state_since": "2026-11-01T00:00:00+00:00",
            "notified_state": "ok",
            "detail": None,
        }
    ],
    "inbox_messages": [
        {
            "id": 41,
            "account_id": ACC,
            "from_agent": "claude-code",
            "to_agent": "muse",
            "body": "비밀 아닌 편지",
            "payload": {"reply_to": 40},
            "created_at": "2026-11-01T00:00:00+00:00",
            "read_at": None,
            "read_via": None,
        },
        {
            "id": 42,
            "account_id": ACC,
            "from_agent": "muse",
            "to_agent": "claude-code",
            "body": "답장",
            "payload": {},
            "created_at": "2026-11-01T00:01:00+00:00",
            "read_at": "2026-11-01T00:02:00+00:00",
            "read_via": "pull",
        },
    ],
    "inbox_webhooks": [
        {
            "account_id": ACC,
            "agent": "hermes",
            "url": "https://hooks.example.com/in",
            "secret": FAKE_WEBHOOK_SECRET,
            "created_at": "2026-11-01T00:00:00+00:00",
            "last_status": 200,
            "last_delivered_at": None,
        }
    ],
    "inbox_agent_profiles": [
        {
            "account_id": ACC,
            "agent": "muse",
            "role": "비서",
            "receives": "pull",
            "updated_at": "2026-11-01T00:00:00+00:00",
            "updated_by": "me",
        }
    ],
}


def fetch(name):
    if name in imp.SKIPPED:
        raise AssertionError(f"{name} must not be read")
    return [dict(r) for r in TABLES[name]]


# ---------- mapping ----------


def test_accounts_take_their_google_identity_and_memory_account():
    rows = imp.map_accounts(TABLES["accounts"], USERS)
    owner, friend = rows
    assert (owner["google_sub"], owner["email"], owner["memory_account"]) == ("g-123", "owner@example.com", "mugeon")
    assert owner["legacy_auth_user_id"] == USER and owner["role"] == "master"
    assert "dream_auto_apply" not in owner
    # No Google identity: no sub, the auth email; the first Google sign-in links it by that email.
    assert (friend["google_sub"], friend["email"]) == (None, "friend@example.com")


def test_tokens_keep_their_hash_and_drop_nothing_they_need():
    live, revoked = imp.map_tokens(TABLES["api_tokens"])
    assert live["token_hash"] == hashlib.sha256(RAW_TOKEN.encode()).hexdigest()
    assert live["scopes"] == ["memory", "sessions:write"]
    assert (live["profile"], live["reads_shared"], live["inject_briefs"]) == (None, True, True)
    assert revoked["scopes"] == ["memory"]  # made before scopes existed
    assert revoked["revoked_at"] == "2026-10-05T00:00:00+00:00"


def test_books_are_written_before_the_principles_that_name_them():
    docs = imp.map_library(TABLES["library_docs"])
    assert [d["id"] for d in docs] == [BOOK, PRINCIPLE]


def test_dream_and_session_tables_are_never_read():
    plan = imp.collect(fetch, USERS)
    assert [t.name for t, _ in plan] == [
        "accounts",
        "api_tokens",
        "library_docs",
        "job_runs",
        "job_states",
        "job_hosts",
        "inbox_messages",
        "inbox_webhooks",
        "inbox_agent_profiles",
    ]


# ---------- writing ----------


async def test_import_writes_everything_and_again_changes_nothing(app, sql, database_url):
    plan = imp.collect(fetch, USERS)
    imp.write(database_url, plan)
    counts = {t.name: sql.execute(f"select count(*) from app.{t.name}").fetchone()[0] for t, _ in plan}  # pyright: ignore[reportArgumentType]
    assert counts == {t: len(TABLES[t]) for t in counts}
    imp.write(database_url, imp.collect(fetch, USERS))  # the second run
    assert {t.name: sql.execute(f"select count(*) from app.{t.name}").fetchone()[0] for t, _ in plan} == counts  # pyright: ignore[reportArgumentType]

    acc = sql.execute("select handle, role, google_sub, email, memory_account from app.accounts where id = %s", (ACC,)).fetchone()
    assert acc == ("mugeon", "master", "g-123", "owner@example.com", "mugeon")
    assert str(sql.execute("select source_id from app.library_docs where id = %s", (PRINCIPLE,)).fetchone()[0]) == BOOK
    assert str(sql.execute("select finished_on from app.library_docs where id = %s", (BOOK,)).fetchone()[0]) == "2026-10-01"
    assert sql.execute("select payload from app.inbox_messages where id = 41").fetchone()[0] == {"reply_to": 40}
    # New letters continue after the old numbers.
    sql.execute("insert into app.inbox_messages (account_id, from_agent, to_agent, body) values (%s, 'a', 'b', 'c')", (ACC,))
    assert sql.execute("select max(id) from app.inbox_messages").fetchone()[0] == 43

    # The old token works as it is: no new token is needed.
    auth = TokenAuthenticator(app.state.db, 300)
    p = await auth.authenticate(RAW_TOKEN)
    assert (p.handle, p.agent, p.memory_account, p.scopes) == ("mugeon", "claude-code", "mugeon", frozenset({"memory"}))
    await auth.drain()


async def test_import_again_keeps_what_folio_decided_after_the_move(sql, database_url):
    """이전 뒤 운영자가 맞춘 기억 계정과 첫 로그인이 이은 Google 연결은 다시 가져와도 그대로다."""
    imp.write(database_url, imp.collect(fetch, USERS))
    sql.execute("update app.accounts set memory_account = 'default', google_sub = 'g-new' where id = %s", (ACC,))
    imp.write(database_url, imp.collect(fetch, USERS))
    assert sql.execute("select memory_account, google_sub from app.accounts where id = %s", (ACC,)).fetchone() == ("default", "g-new")


# ---------- reading Supabase, and what is printed ----------


def _supabase_mock(m: respx.MockRouter) -> None:
    def table(request: httpx.Request) -> httpx.Response:
        assert request.headers["apikey"] == SECRET and request.headers["authorization"] == f"Bearer {SECRET}"
        name = request.url.path.rsplit("/", 1)[1]
        offset = int(request.url.params["offset"])
        return httpx.Response(200, json=TABLES[name][offset : offset + imp.PAGE])

    m.get(url__regex=r"https://supabase\.test/rest/v1/\w+").mock(side_effect=table)
    m.get("https://supabase.test/auth/v1/admin/users").mock(return_value=httpx.Response(200, json={"users": USERS, "aud": "authenticated"}))


def test_dry_run_reads_and_prints_counts_only(sql, capsys):
    out = io.StringIO()
    with respx.mock(assert_all_called=False) as m:
        _supabase_mock(m)
        with httpx.Client() as http:
            imp.run(imp.Supabase("https://supabase.test", SECRET, http), None, dry_run=True, out=out)
    text = out.getvalue()
    assert "미리 보기" in text and "accounts: 2" in text and "inbox_messages: 2" in text and "Google 연결된 계정: 1/2" in text
    for leak in (SECRET, "owner@example.com", "g-123", "비밀 아닌 편지", "whsec_", RAW_TOKEN[:10], TABLES["api_tokens"][0]["token_hash"]):
        assert leak not in text and leak not in capsys.readouterr().out
    assert sql.execute("select count(*) from app.accounts").fetchone()[0] == 0  # nothing written


def test_supabase_errors_say_the_status_and_nothing_else():
    with respx.mock() as m:
        m.get("https://supabase.test/auth/v1/admin/users").mock(return_value=httpx.Response(401, json={"msg": "bad key " + SECRET}))
        with httpx.Client() as http, pytest.raises(imp.ImportFailed) as e:
            imp.Supabase("https://supabase.test", SECRET, http).users()
    assert "401" in str(e.value) and SECRET not in str(e.value)


def test_main_refuses_without_its_settings(monkeypatch, capsys):
    for name in ("SUPABASE_URL", "SUPABASE_SECRET_KEY", "SERVER_DATABASE_URL"):
        monkeypatch.delenv(name, raising=False)
    assert imp.main([]) == 2
    assert "SUPABASE_URL" in capsys.readouterr().err


def test_pages_are_followed(monkeypatch):
    monkeypatch.setattr(imp, "PAGE", 1)
    with respx.mock(assert_all_called=False) as m:
        _supabase_mock(m)
        with httpx.Client() as http:
            rows = imp.Supabase("https://supabase.test", SECRET, http).table("inbox_messages")
    assert [r["id"] for r in rows] == [41, 42]
    assert json.dumps(rows)  # plain JSON rows
