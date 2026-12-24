"""`folio-server` command line.

    folio-server migrate    apply the schema app migrations (Alembic upgrade head) and exit
    folio-server reset-password HANDLE   set a new password (asked for, or the first line of stdin)
    folio-server set-email HANDLE EMAIL  link a password account to a Google identity
    folio-server openapi    print the OpenAPI document (JSON) the web generates its API types from

selfhost/compose.yaml runs `migrate` in a one-off container before the server starts.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import re
import sys

from folio_server.accounts import service as accounts
from folio_server.auth.passwords import MAX_LENGTH, MIN_LENGTH, Passwords
from folio_server.config import Settings
from folio_server.db.engine import Database
from folio_server.db.migrate import current_revision, migrate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="folio-server", description="Folio server")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="schema app 마이그레이션을 끝까지 적용하고 끝낸다 (SERVER_DATABASE_URL)")
    sub.add_parser("openapi", help="OpenAPI 문서(JSON)를 표준 출력에 쓴다. 설정·DB 없이 돈다")
    reset = sub.add_parser("reset-password", help="계정의 비밀번호를 새로 정한다 (묻거나, 표준 입력의 첫 줄을 읽는다)")
    reset.add_argument("handle")
    link = sub.add_parser("set-email", help="아이디로 쓰던 계정에 Google 이메일을 잇는다 (Google 로그인으로 바꾸기 전에)")
    link.add_argument("handle")
    link.add_argument("email")
    args = parser.parse_args(argv)
    if args.command == "openapi":
        from folio_server.main import openapi_schema

        print(json.dumps(openapi_schema(), ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    if args.command == "migrate":
        url = Settings().server_database_url.get_secret_value()  # pyright: ignore[reportCallIssue]
        migrate(url)
        print(f"schema app: {current_revision(url)}")
    if args.command == "reset-password":
        return asyncio.run(_reset_password(args.handle.strip().lower()))
    if args.command == "set-email":
        return asyncio.run(_set_email(args.handle.strip().lower(), args.email.strip()))
    return 0


async def _set_email(handle: str, email: str) -> int:
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        print("이메일 모양이 아닙니다", file=sys.stderr)
        return 1
    db = Database(Settings().server_database_url.get_secret_value(), pool_size=1, max_overflow=0)  # pyright: ignore[reportCallIssue]
    try:
        account = await accounts.set_email(db, handle, email)
    finally:
        await db.close()
    if account is None:
        print("계정이 없거나, 이미 Google과 이어졌거나, 다른 계정이 쓰는 이메일입니다", file=sys.stderr)
        return 1
    print(f"이었습니다: {account.handle}. 다음에 이 Google 계정으로 로그인하면 이 계정으로 들어옵니다")
    return 0


async def _reset_password(handle: str) -> int:
    # Never an argument: those show up in the process list and the shell history.
    password = getpass.getpass("새 비밀번호: ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        print(f"비밀번호는 {MIN_LENGTH}~{MAX_LENGTH}자여야 합니다", file=sys.stderr)
        return 1
    db = Database(Settings().server_database_url.get_secret_value(), pool_size=1, max_overflow=0)  # pyright: ignore[reportCallIssue]
    try:
        account = await accounts.recover(db, handle, await Passwords().hash(password))
    finally:
        await db.close()
    if account is None:
        print("이 아이디의 계정이 없습니다", file=sys.stderr)
        return 1
    print(f"비밀번호를 바꿨습니다: {account.handle} (모든 브라우저에서 로그아웃됨)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
