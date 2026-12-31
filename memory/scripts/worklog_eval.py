"""한 일 평가: 지어낸 하루의 대화를 원문으로 넣고 실제 모델로 하루와 주를 만들어, 저장된 한 일이 그날 있었던 일과 맞는지 센다.

    uv run python scripts/worklog_eval.py                   # 모든 상황을 한 번씩, 임시 Postgres 컨테이너, 노트 뽑기와 같은 모델
    uv run python scripts/worklog_eval.py --set tune        # 지시문을 고칠 때 보는 상황만
    uv run python scripts/worklog_eval.py --busy --times 3  # tune의 여섯 날(대화 24개)을 하루에 몰아넣은 상황 하나를 3번
    uv run python scripts/worklog_eval.py --big --times 3   # 조각 70개를 하루로 합치는 답만 3번 (데이터베이스 없이)
    uv run python scripts/worklog_eval.py --json 결과.json  # 모델의 답과 저장된 하루·주까지 파일로
    uv run python scripts/worklog_eval.py --check           # 맞게 나온 것이 80%보다 적거나 지어낸 것이 상황 수의 10%를 넘으면 1로 끝난다

모델은 로그인된 `claude` 명령(구독)으로 부른다. API 키는 쓰지 않는다. 모델의 답은 실제 코드(worklog/day.py, week.py)가 받아 확인하고 저장한다.
이 명령은 출력 한도를 지키지 않는다. 한도를 넘은 답은 여기서 잘린 답으로 쳐서, 서버에서처럼 실제 코드가 반으로 나눠 다시 묻게 한다.

사례는 scripts/worklog_eval_cases.json에 있다. 모두 지어낸 자료다. 상황 하나가 하루다. 같은 묶음의 상황은 적힌 차례대로 한 주의 월·화·수…가 되고,
하루를 모두 만든 뒤 그 주를 한 번 만든다.
대화가 60개를 넘는 하루(--big)는 scripts/worklog_eval_big.json의 지어낸 조각으로 잰다. 조각의 `work`가 같으면 한 줄이 되어야 한다.
- `set`: tune은 지시문을 고칠 때 보는 상황, hold는 고친 지시문이 처음 보는 말에도 맞는지 보는 상황. 지시문은 tune만 보고 고친다.
- `talks`: 그날의 대화들. `tool`, `repo`, `lines`([시:분, 말한 쪽(user·assistant·automation), 글]). 04:00 전의 시각은 그날 밤(다음 날 새벽)이다.
- `want`: 그날의 한 일. 하나가 화면의 한 줄이다. `name`, `match`(한 일의 제목에서 찾을 정규식), `repo`,
  `done`(끝났나. null이면 어느 쪽이어도 된다), `outputs`(그 일의 PR·이슈. 여기 없는 번호가 그 줄에 나오면 틀린 번호다).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time as timer
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta
from itertools import combinations
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import dream_eval  # 같은 폴더의 scripts/dream_eval.py
import flow_eval

from folio_memory_server import config, container
from folio_memory_server.db.models import RawLine
from folio_memory_server.providers.base import OutputTruncated
from folio_memory_server.providers.llm.prompting import WORK_TOKENS
from folio_memory_server.worklog import clock, day, pieces, store, week

CASES = Path(__file__).with_name("worklog_eval_cases.json")
BIG = Path(__file__).with_name("worklog_eval_big.json")
PROFILE = "personal"
MODEL = config.Settings.model_fields["extract_model"].default
MONDAY = date(2026, 12, 14)
PARALLEL = 4
FOUND, INVENTED = 0.8, 0.1  # --check의 기준: 맞게 나온 것의 몫, 상황마다 지어낸 것
COUNTS = {
    "found": "맞게 나온 것",
    "missed": "빠진 것",
    "invented": "지어낸 것",
    "split": "나뉜 것",
    "wrong_done": "끝남 표시가 틀린 것",
    "wrong_project": "프로젝트가 틀린 것",
    "made_up_numbers": "틀린 번호",
}


class LikeServer(dream_eval.ClaudeCli):
    """서버와 같은 조건으로 부르는 claude 명령: 생각의 세기가 같고, 출력 한도를 넘은 답은 잘린 답이다."""

    def __init__(self, model: str, cwd: str):
        super().__init__(model, cwd)
        self.env["CLAUDE_CODE_EFFORT_LEVEL"] = "medium"  # 서버는 세기를 정하지 않고 부른다. 그때 이 모델의 기본값

    def _parse(self, model, system, user, schema, purpose, max_tokens):
        began = timer.monotonic()
        out, usage = super()._parse(model, system, user, schema, purpose, max_tokens)
        cut = usage.output_tokens > max_tokens
        self.mine.calls[-1] |= {"cut": cut, "seconds": round(timer.monotonic() - began)}
        if cut:
            raise OutputTruncated(purpose, usage)
        return out, usage


def load_cases() -> list[dict]:
    return json.loads(CASES.read_text("utf-8"))["cases"]


def busy(cases: list[dict]) -> dict:
    """tune의 모든 날을 하루에 몰아넣은 상황 하나. 여러 날에 걸친 일은 한 줄만 바라고, 끝났는지는 마지막 날의 것으로 본다."""
    tune = [c for c in cases if c["set"] == "tune"]
    want: dict[str, dict] = {}
    for w in (w for c in tune for w in c["want"]):
        first = want.get(w["name"], w)
        want[w["name"]] = {**first, "done": w["done"], "outputs": [*first["outputs"], *w["outputs"]]}
    return {"kind": "대화가 많은 하루", "set": "tune", "talks": [t for c in tune for t in c["talks"]], "want": list(want.values())}


def _numbers(texts: list[str]) -> set[str]:
    return set().union(*map(pieces._numbers, texts))


def problems(cases: list[dict]) -> list[str]:
    """사례가 재려는 것을 잴 수 있는 모양인지 본다. 틀린 사례는 조용히 틀린 숫자가 된다."""
    out: list[str] = []
    for c in cases:
        name = f"{c['kind']}({c['set']})"
        for talk in c["talks"]:
            last = timedelta(0)
            for at, role, text in talk["lines"]:
                if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at):
                    out.append(f"{name}: 시각 {at}을 읽을 수 없다")
                    continue
                now = _after_midnight(time.fromisoformat(at))
                if now < last:
                    out.append(f"{name}: 시각이 거꾸로 간다 {at}")
                last = now
                if role not in ("user", "assistant", "automation"):
                    out.append(f"{name}: 모르는 말한 쪽 {role}")
                if not text.strip():
                    out.append(f"{name}: 빈 글 {at}")
        said = _numbers([text for talk in c["talks"] for _, _, text in talk["lines"]])
        names = [w["name"] for w in c["want"]]
        out += [f"{name}: 이름이 겹친다 {n}" for n in sorted({n for n in names if names.count(n) > 1})]
        for w in c["want"]:
            if w["repo"] not in {talk["repo"] for talk in c["talks"]}:
                out.append(f"{name} {w['name']}: 저장소 {w['repo']}의 대화가 없다")
            out += [f"{name} {w['name']}: 대화에 없는 번호 {n}" for n in sorted(_numbers(w["outputs"]) - said)]
            try:
                hits = {n for n in names if re.search(w["match"], n, re.I)}
            except re.error as e:
                out.append(f"{name} {w['name']}: 정규식이 틀렸다 {w['match']} ({e})")
                continue
            if w["name"] not in hits:
                out.append(f"{name} {w['name']}: 정규식이 제 이름에 맞지 않는다")
            out += [f"{name} {w['name']}: 정규식이 다른 일에도 맞는다 {n}" for n in sorted(hits - {w["name"]})]
    return out


def judge(want: list[dict], entries: list[dict]) -> dict[str, list[str]]:
    """저장된 한 일(화면의 줄)이 바라는 한 일과 맞는지 세어 숫자마다 그 이름을 준다.

    줄 하나는 한 일 하나의 것이고, 제목이 가리키는 일로만 센다. 지어낸 줄의 설명에도 다른 일의 말은 나온다.
    나뉜 일의 끝남과 프로젝트는 마지막 줄로 본다."""

    hits = [([w["name"] for w in want if re.search(w["match"], e["title"], re.I)], i) for i, e in enumerate(entries)]
    lines: dict[str, list[int]] = {w["name"]: [] for w in want}
    out: dict[str, list[str]] = {k: [] for k in COUNTS}
    for names, i in sorted(hits, key=lambda x: len(x[0])):  # 갈 곳이 하나뿐인 줄부터 자리를 정한다
        if names:
            lines[next((n for n in names if not lines[n]), names[0])].append(i)
        else:
            out["invented"].append(entries[i]["title"])
    for w in want:
        mine = [entries[i] for i in sorted(lines[w["name"]])]
        if not mine:
            out["missed"].append(w["name"])
            continue
        out["found"].append(w["name"])
        out["split"] += [e["title"] for e in mine[1:]]
        if w["done"] is not None and mine[-1]["is_done"] != w["done"]:
            out["wrong_done"].append(mine[-1]["title"])
        if mine[-1]["repo"] != w["repo"]:
            out["wrong_project"].append(f"{mine[-1]['title']} [{mine[-1]['repo']}]")
        out["made_up_numbers"] += [f"{e['title']} (#{n})" for e in mine for n in sorted(_said_numbers(e) - _numbers(w["outputs"]))]
    return out


def _said_numbers(e: dict) -> set[str]:
    """그 줄을 열었을 때 보이는 모든 글의 PR·이슈 번호. 코드는 나온 것과 때의 글만 거른다."""
    return _numbers([e["title"], e["detail"], *e["outputs"], *e["todos"], *e["decisions"], *(x["text"] for x in e["steps"])])


def spilled(found: list[dict]) -> tuple[int, int]:
    """(여러 대화에 걸친 답, 모든 답). 코드는 그런 답을 대화마다 한 조각으로 만들므로 제목과 설명이 같은 조각으로 남는다."""
    answers: dict[tuple[str, str], set[str]] = {}
    for p in found:
        answers.setdefault((p["title"], p["detail"]), set()).add(p["session"])
    return sum(len(sessions) > 1 for sessions in answers.values()), len(answers)


def _after_midnight(t: time) -> timedelta:
    """그날 0시부터 얼마나 지났나. 하루가 바뀌기 전의 새벽은 24시를 넘긴 것으로 본다."""
    return timedelta(days=t < clock.DAY_STARTS, hours=t.hour, minutes=t.minute)


def put(app: container.App, account: str, case: dict, on: date) -> None:
    """그날의 대화를 원문 줄로 넣는다."""
    midnight = datetime.combine(on, time(0), ZoneInfo(app.settings.timezone))
    with app.db.tx() as s:
        for n, talk in enumerate(case["talks"], 1):
            who = {"account": account, "profile": PROFILE, "tool": talk["tool"], "agent": "laptop", "repo": talk["repo"]}
            for i, (at, role, text) in enumerate(talk["lines"]):
                ts = midnight + _after_midnight(time.fromisoformat(at))
                s.add(RawLine(session_id=f"{on}-{n}", line_uuid=f"{on}-{n}-{i}", role=role, text=text, ts=ts, **who))


def run_day(app: container.App, llm: Any, case: dict, account: str, on: date) -> dict:
    """llm: 부른 기록을 `mine.calls`에 남기는 모델 (ClaudeCli)."""
    llm.mine.calls = calls = []
    out: dict[str, Any] = {"kind": case["kind"], "set": case["set"], "day": on.isoformat(), "calls": calls}
    put(app, account, case, on)
    try:
        day.run(app, account, PROFILE, on)
        with app.db.tx() as s:
            made = store.row(s, account, PROFILE, "day", on)
        assert made is not None and made.body is not None
    except Exception as e:  # 답을 받지 못한 상황은 맞은 것도 틀린 것도 아니다
        return out | {"error": repr(e)[:500]}
    return out | {**made.body, "pieces": made.pieces, "judged": judge(case["want"], made.body["entries"])}


def run_week(app: container.App, llm: Any, part: str, account: str) -> dict:
    llm.mine.calls = calls = []
    out: dict[str, Any] = {"set": part, "calls": calls}
    try:
        week.run(app, account, PROFILE, MONDAY)
        with app.db.tx() as s:
            made = store.row(s, account, PROFILE, "week", MONDAY)
        return out | {"body": made.body if made else None}
    except Exception as e:
        return out | {"error": repr(e)[:500]}


def measure(app: container.App, llm: Any, cases: list[dict], times: int) -> tuple[list[dict], list[dict]]:
    """(하루마다의 결과, 주마다의 결과). 묶음마다, 돌릴 때마다 계정 하나를 쓴다."""
    parts = list(dict.fromkeys(c["set"] for c in cases))
    todo = [
        (c, f"{part}-{t}", MONDAY + timedelta(days=i))
        for t in range(times)
        for part in parts
        for i, c in enumerate(c for c in cases if c["set"] == part)
    ]
    with ThreadPoolExecutor(PARALLEL) as ex:
        runs = list(ex.map(lambda x: run_day(app, llm, *x), todo))
        weeks = list(ex.map(lambda x: run_week(app, llm, *x), [(part, f"{part}-{t}") for t in range(times) for part in parts]))
    return runs, weeks


def merged(pieces: list[dict], entries: list[dict]) -> dict[str, int]:
    """합친 답을 조각의 짝으로 센다: 한 줄이 되어야 할 짝, 그 가운데 된 짝, 다른 일인데 합친 짝, 화면의 줄 수."""
    work = {p["id"]: p["work"] for p in pieces}
    rows: list[list[int]] = []
    free = set(work)
    for e in entries:  # 저장하는 코드처럼 조각은 처음 나온 줄의 것이다
        if mine := sorted(free.intersection(e["piece_ids"])):
            rows.append(mine)
            free.difference_update(mine)
    want = {x for x in combinations(sorted(work), 2) if work[x[0]] == work[x[1]]}
    made = {x for row in rows for x in combinations(row, 2)}
    return {"want": len(want), "right": len(want & made), "wrong": len(made - want), "rows": len(rows) + len(free)}


def run_big(llm: Any, times: int) -> list[dict]:
    pieces = json.loads(BIG.read_text("utf-8"))

    def once(_: int) -> dict:
        llm.mine.calls = calls = []
        try:
            llm.work_day(MONDAY.isoformat(), pieces)
        except OutputTruncated:
            pass  # 잘린 답도 얼마나 길었는지는 calls에 남는다
        return calls[-1] | merged(pieces, calls[-1]["answer"]["entries"])

    with ThreadPoolExecutor(PARALLEL) as ex:
        return list(ex.map(once, range(times)))


def report_big(runs: list[dict]) -> str:
    return "\n".join(
        f"{'✗' if r['cut'] or r['wrong'] or r['right'] < r['want'] else '✓'} 합친 짝 {r['right']}/{r['want']} · 잘못 합친 짝 {r['wrong']}"
        f" · 줄 {r['rows']} · 출력 {r['out']:,}토큰{' (한도를 넘음)' if r['cut'] else ''} · {r['seconds']}초"
        for r in runs
    )


def _total(runs: list[dict], key: str) -> int:
    return sum(len(r["judged"][key]) for r in runs if "judged" in r)


def good_enough(runs: list[dict]) -> bool:
    found, wanted = _total(runs, "found"), _total(runs, "found") + _total(runs, "missed")
    return found >= wanted * FOUND and _total(runs, "invented") <= len(runs) * INVENTED


def report(runs: list[dict], weeks: list[dict]) -> str:
    asked = [c for x in [*runs, *weeks] for c in x["calls"]]
    over, answers = (sum(x) for x in zip(*(spilled(r.get("pieces", [])) for r in runs), strict=True))
    wanted = _total(runs, "found") + _total(runs, "missed")
    out = [
        f"{COUNTS['found']} {_total(runs, 'found')}/{wanted} · "
        + " · ".join(f"{name} {_total(runs, k)}" for k, name in COUNTS.items() if k != "found")
        + f" · 상황 {len(runs)} (답을 받지 못한 것 {sum('error' in x for x in [*runs, *weeks])})",
        f"모델 {sorted({m for c in asked for m in c['models']})} · 부른 횟수 {len(asked)}"
        f" · 입력 {sum(c['in'] for c in asked):,}토큰 · 출력 {sum(c['out'] for c in asked):,}토큰"
        f" · 출력 한도({WORK_TOKENS:,}토큰)를 넘은 답 {sum(c['cut'] for c in asked)} · 여러 대화에 걸친 조각 {over}/{answers}",
        f"가장 큰 답 {max((c['out'] for c in asked), default=0):,}토큰 · 가장 오래 걸린 답 {max((c['seconds'] for c in asked), default=0)}초",
    ]
    for r in runs:
        head = f"{r['kind']} | {r['set']}"
        if "error" in r:
            out.append(f"✗ {head} | {r['error']}")
            continue
        wrong = [f"{name}: {', '.join(r['judged'][k])}" for k, name in COUNTS.items() if k != "found" and r["judged"][k]]
        found = len(r["judged"]["found"])
        out.append(" | ".join([f"{'✗' if wrong else '✓'} {head}", f"{found}/{found + len(r['judged']['missed'])}", *wrong]))
    out += [f"✗ 주 | {w['set']} | {w['error']}" for w in weeks if "error" in w]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--times", type=int, default=1, help="상황마다 돌리는 횟수")
    which = ap.add_mutually_exclusive_group()
    which.add_argument("--set", choices=("tune", "hold"), help="이 묶음만")
    which.add_argument("--busy", action="store_true", help="tune의 모든 대화를 하루에 몰아넣은 상황 하나만")
    which.add_argument("--big", action="store_true", help="조각 70개를 하루로 합치는 답만")
    ap.add_argument("--json", type=Path, help="상황마다의 결과와 모델의 답을 이 파일로")
    ap.add_argument("--check", action="store_true", help="기준에 못 미치면 1로 끝난다")
    a = ap.parse_args()
    if a.big:
        with tempfile.TemporaryDirectory() as cwd:
            big = run_big(LikeServer(MODEL, cwd), a.times)
        print(report_big(big))
        if a.json:
            a.json.write_text(json.dumps(big, ensure_ascii=False, indent=1), "utf-8")
        return int(a.check and any(r["cut"] or r["wrong"] or r["right"] < r["want"] * FOUND for r in big))
    cases = load_cases()
    if wrong := problems(cases):
        print("\n".join(wrong), file=sys.stderr)
        return 2
    cases = [busy(cases)] if a.busy else [c for c in cases if not a.set or c["set"] == a.set]
    with flow_eval.temp_database() as url, tempfile.TemporaryDirectory() as cwd:
        app = flow_eval.build_app(url, real=False)
        app.llm = llm = LikeServer(MODEL, cwd)
        try:
            runs, weeks = measure(app, llm, cases, a.times)
        finally:
            app.close()
    print(report(runs, weeks))
    if a.json:
        a.json.write_text(json.dumps({"days": runs, "weeks": weeks}, ensure_ascii=False, indent=1), "utf-8")
    if any("error" in x for x in [*runs, *weeks]):
        return 1
    return 0 if good_enough(runs) or not a.check else 1


if __name__ == "__main__":
    sys.exit(main())
