"""The real job store with a window onto its tables, a switch that plays an outage, and a fake mailer."""

from folio_server.jobs.alerts import MailError
from folio_server.jobs.repo import JobStore
from folio_server.shared.errors import StoreUnavailable
from folio_server.shared.rows import plain

# Calls that change something (counted in `writes`).
_WRITES = {
    "open_run",
    "finish_run",
    "insert_missed",
    "delete_runs_before",
    "ensure_states",
    "set_state",
    "set_judged",
    "ensure_hosts",
    "heartbeat",
    "set_host_state",
    "mark_notified",
    "forget",
}
_ALL = [n for n in vars(JobStore) if not n.startswith("_")]


class FakeMailer:
    def __init__(self):
        self.sent: list[tuple[str, str]] = []
        self.failing = False

    async def send(self, subject: str, body: str) -> None:
        if self.failing:
            raise MailError("down")
        self.sent.append((subject, body))

    def subjects(self) -> list[str]:
        return [subject for subject, _ in self.sent]


def _rows(sql, query: str) -> list[dict]:
    cur = sql.execute(query)
    cols = [c.name for c in cur.description]
    return [{k: plain(v) for k, v in zip(cols, r, strict=True)} for r in cur.fetchall()]


class SpyJobStore(JobStore):
    """JobStore against the test database, plus `runs`, `job_states`, `job_hosts`, `down` and `writes`."""

    def __init__(self, db, sql):
        super().__init__(db)
        self._sql = sql
        self.down = False
        self.writes = 0

    @property
    def runs(self) -> list[dict]:
        return _rows(self._sql, "select * from app.job_runs order by started_at, id")

    @property
    def job_states(self) -> dict[str, dict]:
        return {r["job"]: r for r in _rows(self._sql, "select * from app.job_states order by job")}

    @property
    def job_hosts(self) -> dict[str, dict]:
        return {r["host"]: r for r in _rows(self._sql, "select * from app.job_hosts order by host")}


def _guarded(name: str):
    real = getattr(JobStore, name)

    async def call(self, *args, **kwargs):
        if self.down:
            raise StoreUnavailable("down")
        if name in _WRITES:
            self.writes += 1
        return await real(self, *args, **kwargs)

    call.__name__ = name
    return call


for _name in _ALL:
    setattr(SpyJobStore, _name, _guarded(_name))


def install(app, sql) -> SpyJobStore:
    store = SpyJobStore(app.state.db, sql)
    app.state.job_store = store
    return store
