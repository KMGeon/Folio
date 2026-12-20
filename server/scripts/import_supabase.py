"""Move the old Supabase data into schema app (DESIGN 7장).

    SUPABASE_URL=... SUPABASE_SECRET_KEY=... SERVER_DATABASE_URL=... \\
        uv run python scripts/import_supabase.py [--dry-run]

Reads every table the server still needs through Supabase's REST API with the secret key, and
the auth users (with their Google identity) through the auth admin API. Writes them with
upserts keyed by the old ids, so running it again changes nothing new. Token hashes move as they
are (sha256 hex, the same scheme), so no token has to be made again.

Not moved: session_chunks, dream_runs, dream_cards (the old Dream; kept only as exported files).
Nothing but table names and counts is ever printed: no row contents, no keys.
Run it through `op run` so the values come from 1Password and never touch the shell history.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Iterable
from typing import Any

import httpx
from sqlalchemy import Table, create_engine, func, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from folio_server.db.engine import connect_args, sqlalchemy_url
from folio_server.db.migrate import migrate
from folio_server.db.models import (
    Account,
    ApiToken,
    InboxAgentProfile,
    InboxMessage,
    InboxWebhook,
    JobHost,
    JobRun,
    JobState,
    LibraryDoc,
)

PAGE = 1000
TIMEOUT = 60.0
BATCH = 500
SKIPPED = ("session_chunks", "dream_runs", "dream_cards")
TOKEN_SCOPES = ("memory", "sessions:write", "jobs:report")


class ImportFailed(Exception):
    """Something to tell the operator, without any secret or row content in it."""


# ---------- reading Supabase ----------

Fetch = Callable[[str], list[dict]]


class Supabase:
    def __init__(self, url: str, key: str, http: httpx.Client | None = None):
        self._base = url.rstrip("/")
        self._headers = {"apikey": key, "Authorization": f"Bearer {key}", "Accept": "application/json"}
        self._http = http or httpx.Client(timeout=TIMEOUT)

    def _get(self, path: str, params: dict[str, Any], headers: dict[str, str] | None = None) -> Any:
        try:
            resp = self._http.get(self._base + path, params=params, headers={**self._headers, **(headers or {})})
        except httpx.RequestError as e:
            raise ImportFailed(f"{path}: Supabase에 연결할 수 없습니다 ({type(e).__name__})") from None
        if resp.status_code >= 400:
            raise ImportFailed(f"{path}: Supabase가 {resp.status_code}로 답했습니다")
        return resp.json()

    def table(self, name: str) -> list[dict]:
        """Every row of a public table, a page at a time, in a stable order."""
        out: list[dict] = []
        while True:
            rows = self._get(f"/rest/v1/{name}", {"select": "*", "limit": str(PAGE), "offset": str(len(out)), "order": ORDER[name]})
            if not isinstance(rows, list):
                raise ImportFailed(f"{name}: 표 대신 다른 답이 왔습니다")
            out.extend(rows)
            if len(rows) < PAGE:
                return out

    def users(self) -> list[dict]:
        """Every auth user with its identities (GET /auth/v1/admin/users, page by page)."""
        out: list[dict] = []
        page = 1
        while True:
            data = self._get("/auth/v1/admin/users", {"page": str(page), "per_page": str(PAGE)})
            users = data.get("users") if isinstance(data, dict) else None
            if not isinstance(users, list):
                raise ImportFailed("auth users: 사용자 목록 대신 다른 답이 왔습니다")
            out.extend(users)
            if len(users) < PAGE:
                return out
            page += 1


ORDER = {
    "accounts": "created_at.asc,id.asc",
    "api_tokens": "created_at.asc,id.asc",
    "library_docs": "created_at.asc,id.asc",
    "job_runs": "started_at.asc,id.asc",
    "job_states": "job.asc",
    "job_hosts": "host.asc",
    "inbox_messages": "id.asc",
    "inbox_webhooks": "account_id.asc,agent.asc",
    "inbox_agent_profiles": "account_id.asc,agent.asc",
}


# ---------- mapping (pure: tested with fixtures) ----------


def _pick(row: dict, columns: Iterable[str]) -> dict:
    return {c: row.get(c) for c in columns}


def google_identity(user: dict) -> tuple[str | None, str | None]:
    """(Google sub, verified email) of a Supabase auth user; (None, None) without a Google identity."""
    for ident in user.get("identities") or []:
        if not isinstance(ident, dict) or ident.get("provider") != "google":
            continue
        data = ident.get("identity_data") or {}
        sub = data.get("sub") or data.get("provider_id") or ident.get("provider_id")
        email = data.get("email") or ident.get("email")
        return (str(sub) if sub else None, email.strip().lower() if isinstance(email, str) and email.strip() else None)
    return None, None


def map_accounts(rows: list[dict], users: list[dict]) -> list[dict]:
    by_id = {u.get("id"): u for u in users if isinstance(u, dict)}
    out = []
    for r in rows:
        user = by_id.get(r.get("auth_user_id")) or {}
        sub, google_email = google_identity(user)
        email = google_email or (user.get("email") or "").strip().lower() or None
        out.append(
            {
                "id": r["id"],
                "handle": r["handle"],
                "role": r.get("role") or "member",
                "google_sub": sub,
                "email": email,
                # memory's account string: the handle, as the mem0 memories were stored under it.
                "memory_account": r["handle"],
                "legacy_auth_user_id": r.get("auth_user_id"),
                "created_at": r.get("created_at"),
            }
        )
    return out


def map_tokens(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        scopes = [s for s in (r.get("scopes") or ["memory"]) if s in TOKEN_SCOPES] or ["memory"]
        out.append(
            {
                **_pick(r, ("id", "account_id", "name", "agent", "prefix", "token_hash", "created_at", "last_used_at", "revoked_at")),
                "scopes": scopes,
                # Before memory profiles: not locked, reads everything shared, gets the brief.
                "profile": None,
                "reads_shared": True,
                "inject_briefs": True,
            }
        )
    return out


LIBRARY_COLUMNS = (
    "id",
    "account_id",
    "title",
    "kind",
    "summary",
    "tags",
    "files",
    "author",
    "reading_status",
    "finished_on",
    "source_id",
    "source_note",
    "created_at",
    "updated_at",
)


def map_library(rows: list[dict]) -> list[dict]:
    """Docs without a source first, so a principle's book is always written before it."""
    docs = [{**_pick(r, LIBRARY_COLUMNS), "author": r.get("author") or "", "source_note": r.get("source_note") or ""} for r in rows]
    return sorted(docs, key=lambda d: d["source_id"] is not None)


def same(columns: tuple[str, ...]) -> Callable[[list[dict]], list[dict]]:
    return lambda rows: [_pick(r, columns) for r in rows]


# (Supabase table, schema-app model, mapping). In the order the foreign keys need.
PLAN: list[tuple[str, Any, Callable[[list[dict]], list[dict]]]] = [
    ("api_tokens", ApiToken, map_tokens),
    ("library_docs", LibraryDoc, map_library),
    (
        "job_runs",
        JobRun,
        same(("id", "job", "status", "scheduled_for", "started_at", "finished_at", "host", "attempts", "exit_code", "summary", "error")),
    ),
    ("job_states", JobState, same(("job", "state", "state_since", "notified_state", "detail", "judged_until"))),
    (
        "job_hosts",
        JobHost,
        same(("host", "first_seen_at", "last_seen_at", "busy", "version", "manifest", "state", "state_since", "notified_state", "detail")),
    ),
    (
        "inbox_messages",
        InboxMessage,
        same(("id", "account_id", "from_agent", "to_agent", "body", "payload", "created_at", "read_at", "read_via")),
    ),
    ("inbox_webhooks", InboxWebhook, same(("account_id", "agent", "url", "secret", "created_at", "last_status", "last_delivered_at"))),
    ("inbox_agent_profiles", InboxAgentProfile, same(("account_id", "agent", "role", "receives", "updated_at", "updated_by"))),
]


def collect(fetch: Fetch, users: list[dict]) -> list[tuple[Table, list[dict]]]:
    """Everything to write, mapped, in foreign-key order. Accounts come first."""
    plan: list[tuple[Table, list[dict]]] = [(Account.__table__, map_accounts(fetch("accounts"), users))]  # type: ignore[list-item]
    for name, model, mapping in PLAN:
        plan.append((model.__table__, mapping(fetch(name))))
    return plan


# ---------- writing ----------


# Folio 가 이전 뒤에 스스로 정하는 칸: 다시 가져와도 이미 있는 값을 덮지 않는다.
# (첫 Google 로그인이 잇는 google_sub, 운영자가 실제 기억 계정에 맞춘 memory_account)
FOLIO_OWNED: dict[str, frozenset[str]] = {
    "accounts": frozenset({"google_sub", "memory_account"}),
}


def upsert(conn, table: Table, rows: list[dict]) -> None:
    keys = [c.name for c in table.primary_key.columns]
    owned = FOLIO_OWNED.get(table.name, frozenset())
    for i in range(0, len(rows), BATCH):
        chunk = rows[i : i + BATCH]
        stmt = pg_insert(table).values(chunk)
        update = {c: func.coalesce(table.c[c], stmt.excluded[c]) if c in owned else stmt.excluded[c] for c in chunk[0] if c not in keys}
        conn.execute(stmt.on_conflict_do_update(index_elements=keys, set_=update) if update else stmt.on_conflict_do_nothing())


def write(url: str, plan: list[tuple[Table, list[dict]]]) -> None:
    engine = create_engine(sqlalchemy_url(url), connect_args=connect_args())
    try:
        with engine.begin() as conn:
            for table, rows in plan:
                if rows:
                    upsert(conn, table, rows)
            # Old letter numbers were kept: new ones continue after the highest.
            conn.execute(
                text(
                    "select setval(pg_get_serial_sequence('app.inbox_messages', 'id'), greatest((select max(id) from app.inbox_messages), 1))"
                )
            )
    finally:
        engine.dispose()


def report(plan: list[tuple[Table, list[dict]]], users: list[dict], dry_run: bool, out=sys.stdout) -> None:
    head = "미리 보기 (쓰지 않음)" if dry_run else "옮김"
    print(f"{head}: auth 사용자 {len(users)}명", file=out)
    for table, rows in plan:
        print(f"  {table.name}: {len(rows)}", file=out)
    linked = sum(1 for r in plan[0][1] if r["google_sub"])
    print(f"  Google 연결된 계정: {linked}/{len(plan[0][1])}", file=out)
    print(f"  옮기지 않음: {', '.join(SKIPPED)}", file=out)


def run(supabase: Supabase, database_url: str | None, dry_run: bool, out=sys.stdout) -> list[tuple[Table, list[dict]]]:
    users = supabase.users()
    plan = collect(supabase.table, users)
    if not dry_run:
        assert database_url
        migrate(database_url)
        write(database_url, plan)
    report(plan, users, dry_run, out)
    return plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="옛 Supabase 자료를 schema app 으로 옮긴다")
    parser.add_argument("--dry-run", action="store_true", help="읽기만 하고 표마다 몇 줄인지만 보여 준다")
    args = parser.parse_args(argv)
    missing = [n for n in ("SUPABASE_URL", "SUPABASE_SECRET_KEY") if not os.environ.get(n)]
    if not args.dry_run and not os.environ.get("SERVER_DATABASE_URL"):
        missing.append("SERVER_DATABASE_URL")
    if missing:
        print(f"환경 변수가 없습니다: {', '.join(missing)}", file=sys.stderr)
        return 2
    supabase = Supabase(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])
    try:
        run(supabase, os.environ.get("SERVER_DATABASE_URL"), args.dry_run)
    except ImportFailed as e:
        print(str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
