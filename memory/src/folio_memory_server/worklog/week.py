"""한 주를 만든다: 그 주의 하루들이 정리한 한 일로 요약과 프로젝트별 한 문장을 쓰고, 그사이 끝난 남은 일을 찾는다."""

from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any

from folio_memory_server.shared.app import App
from folio_memory_server.worklog import clock, pieces, store


def run(app: App, account: str, profile: str, week: date, job_id: int | None = None) -> dict[str, int]:
    """하루들이 그대로면 AI를 부르지 않는다. 만드는 사이에 하루가 바뀌면 처음부터 다시 한다."""
    for _ in range(store.TRIES):
        with app.db.tx() as s:
            w = store.row(s, account, profile, "week", week)
            if w is None or not w.stale:
                return {"days": 0}
            days = store.bodies(s, account, profile, week)
        body, model = _compose(app, account, profile, week, days, job_id)
        with app.db.tx() as s:
            if store.save_week(s, account, profile, week, days, body, model):
                return {"days": len(days)}
    raise store.Changed(f"worklog week {week}: kept changing while being made")


def _compose(
    app: App, account: str, profile: str, week: date, days: dict[date, dict[str, Any]], job_id: int | None
) -> tuple[dict[str, Any], str | None]:
    """하루들 → (주의 본문, 쓴 모델). 한 일이 없으면 AI를 부르지 않고 빈 주로 끝낸다."""
    done = [(day.isoformat(), e) for day, body in days.items() for e in body["entries"]]
    entries = [
        {"id": i, "day": day, "minutes": clock.minutes(store.load_blocks(e)), **{k: e[k] for k in ("repo", "title", "detail", "is_done")}}
        for i, (day, e) in enumerate(done, 1)
    ]
    todos = [{"id": i, "day": day, "text": t} for i, (day, t) in enumerate(((day, t) for day, e in done for t in e["todos"]), 1)]
    size = sum(len(e["title"]) + len(e["detail"]) for e in entries) + sum(len(t["text"]) for t in todos)
    if size > app.settings.extract_input_chars:  # 하루와 같이 설명부터 뺀다
        entries = [{**e, "detail": ""} for e in entries]

    def ask(part: list[dict[str, Any]]):
        spent: Counter[str] = Counter()
        for e in part:
            if e["repo"]:
                spent[e["repo"]] += e["minutes"]
        return app.llm.work_week(week.isoformat(), part, todos, [name for name, _ in spent.most_common()])

    answers = pieces.in_halves(app, ask, entries, account, profile, job_id) if entries else []
    repos = {e["repo"] for e in entries if e["repo"]}
    projects: dict[str, str] = {}
    for _, out, _ in answers:
        for p in out.projects:
            if p.project in repos and p.text.strip():
                projects[p.project] = pieces.short(f"{projects.get(p.project, '')} {p.text}", pieces.DETAIL)
    closed = {i for _, out, _ in answers for i in out.closed_todo_ids}
    return {
        "summary": pieces.summary(out.summary for _, out, _ in answers),
        "projects": projects,
        "closed": [{"day": t["day"], "text": t["text"]} for t in todos if t["id"] in closed],
    }, next((usage.model for _, _, usage in answers if usage), None)
