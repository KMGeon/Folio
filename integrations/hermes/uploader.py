"""대화를 뒤에서 차례로 올린다. 답을 기다리는 사람을 서버 응답이 붙잡지 않게 한다."""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass
from typing import Any

from .lib.folio_memory.client import MemoryClient
from .lib.folio_memory.state import log

MAX_WAITING = 200  # 서버가 오래 꺼져 있어도 메모리가 끝없이 늘지 않게 오래된 것부터 버린다
DRAIN_SECONDS = 8.0


@dataclass(frozen=True)
class Job:
    session_id: str
    lines: list[dict[str, Any]]
    repo: str | None
    flush: bool


class Uploader:
    """못 올린 차례는 남겨 두고 다음 차례가 올 때 순서대로 다시 올린다. 프로세스가 끝나면 남은 것은 사라진다.

    남은 차례도 가장 최근에 받은 클라이언트로 올린다: 틀린 이름이나 토큰으로 거절된 차례가 설정을 고친 뒤에도 줄을 막지 않게.
    뒤의 스레드에서는 설정을 읽을 수 없다. Hermes가 비밀값을 대화 차례 안에서만 내준다."""

    def __init__(self) -> None:
        self._waiting: deque[Job] = deque(maxlen=MAX_WAITING)
        self._client: MemoryClient | None = None
        self._lock = threading.Lock()
        self._worker: threading.Thread | None = None

    def put(
        self, client: MemoryClient, session_id: str, lines: list[dict[str, Any]], *, repo: str | None = None, flush: bool = False
    ) -> None:
        with self._lock:
            if len(self._waiting) == MAX_WAITING:
                log("hermes upload: queue full, dropped the oldest turn")
            self._client = client
            self._waiting.append(Job(session_id, lines, repo, flush))
            self._start()

    def drain(self, timeout: float = DRAIN_SECONDS) -> None:
        """남은 것을 한 번 더 올려 보고 기다린다."""
        with self._lock:
            if self._waiting:
                self._start()
            worker = self._worker
        if worker is not None:
            worker.join(timeout)

    def _start(self) -> None:
        if self._worker is None:
            self._worker = threading.Thread(target=self._run, name="folio-upload", daemon=True)
            self._worker.start()

    def _run(self) -> None:
        while True:
            with self._lock:
                client = self._client
                if not self._waiting or client is None:
                    self._worker = None
                    return
                job = self._waiting[0]
            try:
                r = client.upload_lines(job.session_id, job.lines, repo=job.repo, agent="hermes", flush=job.flush)
                log(f"hermes {job.session_id}: uploaded {r['inserted']} new / {r['duplicates']} dup")
            except Exception as e:  # noqa: BLE001 - 올리기가 실패해도 대화는 이어진다
                log(f"hermes upload failed: {type(e).__name__}: {e}")
                with self._lock:
                    if self._client is not None and self._client.config != client.config:
                        continue  # 올리는 사이에 설정이 고쳐졌다
                    self._worker = None
                return
            with self._lock:
                if self._waiting and self._waiting[0] is job:
                    self._waiting.popleft()
