"""`folio-server` command line.

    folio-server migrate    apply the schema app migrations (Alembic upgrade head) and exit
    folio-server openapi    print the OpenAPI document (JSON) the web generates its API types from

The deploy controller runs `migrate` in a one-off container before it switches slots.
"""

from __future__ import annotations

import argparse
import json
import sys

from folio_server.config import Settings
from folio_server.db.migrate import current_revision, migrate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="folio-server", description="Folio server")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="schema app 마이그레이션을 끝까지 적용하고 끝낸다 (SERVER_DATABASE_URL)")
    sub.add_parser("openapi", help="OpenAPI 문서(JSON)를 표준 출력에 쓴다. 설정·DB 없이 돈다")
    args = parser.parse_args(argv)
    if args.command == "openapi":
        from folio_server.main import openapi_schema

        print(json.dumps(openapi_schema(), ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    if args.command == "migrate":
        url = Settings().server_database_url.get_secret_value()  # pyright: ignore[reportCallIssue]
        migrate(url)
        print(f"schema app: {current_revision(url)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
