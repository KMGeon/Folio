"""Operator: make one account the master.  python -m folio_server.accounts.bootstrap EMAIL"""

import asyncio
import sys

from folio_server.accounts.service import bootstrap_master
from folio_server.config import Settings
from folio_server.db.engine import Database


async def _main(email: str) -> int:
    db = Database(Settings().server_database_url.get_secret_value(), pool_size=1, max_overflow=0)  # pyright: ignore[reportCallIssue]
    try:
        account = await bootstrap_master(db, email)
    except LookupError as e:
        print(e, file=sys.stderr)
        return 1
    finally:
        await db.close()
    print(f"master: {account.handle}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    sys.exit(asyncio.run(_main(sys.argv[1])))
