"""작업자가 살아 있다는 신호. 작업과 따로 도는 실이 남기므로 긴 드림이 도는 동안에도 끊기지 않는다. 점검(/checks)이 읽는다."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert

from folio_memory_server.db.models import WorkerSignal
from folio_memory_server.shared.app import App

log = logging.getLogger("folio_memory.worker")
EVERY_SECONDS = 30.0
FORGET_AFTER = timedelta(days=1)  # 작업자는 뜰 때마다 이름이 바뀐다. 지난 이름은 이만큼 두었다 지운다


def sign(app: App, worker_id: str) -> None:
    with app.db.tx() as s:
        s.execute(
            insert(WorkerSignal)
            .values(worker_id=worker_id, seen_at=func.now())
            .on_conflict_do_update(index_elements=[WorkerSignal.worker_id], set_={"seen_at": func.now()})
        )
        s.execute(delete(WorkerSignal).where(WorkerSignal.seen_at < func.now() - FORGET_AFTER))


@contextmanager
def signalling(app: App, worker_id: str) -> Iterator[None]:
    stop = threading.Event()

    def beat() -> None:
        while True:
            try:
                sign(app, worker_id)
            except Exception:  # DB 끊김: 다음 차례에 다시
                log.exception("worker signal failed")
            if stop.wait(EVERY_SECONDS):
                return

    t = threading.Thread(target=beat, name="presence", daemon=True)
    t.start()
    try:
        yield
    finally:
        stop.set()
        t.join()
