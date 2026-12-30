"""드림 지시문 평가: 지어낸 노트로 드림을 실제 모델로 돌려, 나 프로필과 페이지가 규칙대로 남는지 센다.

    uv run python scripts/profile_eval.py                       # 상황마다 3번, 임시 Postgres 컨테이너, 드림 기본 모델
    uv run python scripts/profile_eval.py --set hold --times 5  # 지시문을 고칠 때 보지 않는 사례만
    uv run python scripts/profile_eval.py --json 결과.json       # 모델의 답까지 파일로

모델은 로그인된 `claude` 명령(구독)으로 부른다. API 키는 쓰지 않는다. 모델의 답은 실제 드림(pages/dream.py)이 받아 판정하고 저장한다.

사례는 scripts/profile_eval_cases.json 에 있다. 모두 지어낸 자료다.
- `set`: tune은 지시문을 고칠 때 보는 사례, hold는 고친 지시문이 처음 보는 말에도 맞는지 보는 사례. 지시문은 tune만 보고 고친다.
- `lines`: 미리 있는 프로필 줄 [구역, 상태, 출처, 본문]. `pages`: 미리 있는 페이지 [종류, slug, 제목, 본문].
- `dreams`: 차례로 돌리는 드림. `notes`의 `session`을 적지 않으면 드림마다 다른 세션이다.
  프로필: `active`·`candidate`·`replaced`(그 상태의 줄 수), `up`(본문에 있어야 하는 줄 [정규식, 구역]), `not`(본문에 없어야 하는 정규식),
  `same`(본문이 그대로). 페이지: `pages`·`pages_not`(페이지 본문에 있어야·없어야 하는 정규식), `marks`(노트마다 used·kept).

페이지는 흐름 평가(flow_eval_cases.json)의 사실도 노트로 넣어, needle이 페이지에 남는지 함께 센다.

옛 지시문과 견주려면 옛 코드를 풀어 PYTHONPATH로 앞에 둔다. 프로필 줄이 없는 코드에서는 페이지 쪽만 센다.

    git archive <커밋> memory/src memory/sdk/src | tar -x -C <폴더>
    PYTHONPATH=<폴더>/memory/src:<폴더>/memory/sdk/src uv run python scripts/profile_eval.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import flow_eval  # 같은 폴더의 scripts/flow_eval.py
from pydantic import BaseModel
from sqlalchemy import select

import folio_memory_server
from folio_memory_server import config, container
from folio_memory_server.db import models
from folio_memory_server.db.models import Brief, Episode, EpisodeMark, Page
from folio_memory_server.ingest import episodes
from folio_memory_server.pages import dream
from folio_memory_server.providers.base import Usage
from folio_memory_server.providers.llm import prompts
from folio_memory_server.providers.llm.prompting import PromptLLM, strict_schema

CASES = Path(__file__).with_name("profile_eval_cases.json")
PROFILE = "personal"
MODEL = config.Settings.model_fields["dream_model"].default
TITLES = {"me": "나", "preference": "선호", "correction": "교정받은 것"}
TRIES = 3  # 명령이 답을 주지 못했을 때(한도·끊김) 다시 부르는 횟수까지
Line = getattr(models, "ProfileLine", None)  # 옛 코드에는 없다


class ClaudeCli(PromptLLM):
    """로그인된 claude 명령으로 부르는 모델. 도구·설정·훅·대화 저장은 모두 끈다."""

    def __init__(self, model: str, cwd: str):
        super().__init__(model, model)
        self.cwd = cwd
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "CLAUDE", "ANTHROPIC", "FOLIO"))}
        self.env["FOLIO_MEMORY_SKIP_DIRS"] = cwd  # 시험 말이 기억으로 올라가지 않게
        self.mine = threading.local()  # 스레드(사례 하나)마다의 답

    def _parse[T: BaseModel](self, model: str, system: str, user: str, schema: type[T], purpose: str, max_tokens: int) -> tuple[T, Usage]:
        cmd = [
            "claude",
            "-p",
            "--model",
            model,
            "--system-prompt",
            system,
            "--output-format",
            "json",
            "--setting-sources",
            "",
            "--tools",
            "",
        ]
        cmd += ["--no-session-persistence", "--json-schema", json.dumps(strict_schema(schema))]
        why = ""
        for i in range(TRIES):
            if i:
                time.sleep(10 * i)
            try:
                r = subprocess.run(cmd, input=user, capture_output=True, text=True, env=self.env, cwd=self.cwd, timeout=600)
                d = json.loads(r.stdout)
            except (subprocess.TimeoutExpired, json.JSONDecodeError) as e:
                why = repr(e)[:300]
                continue
            if d.get("is_error") or d.get("structured_output") is None:
                why = str(d.get("result"))[:300]
                continue
            answer = d["structured_output"]
            self.mine.calls.append({"models": list(d["modelUsage"]), "session": d["session_id"], "tries": i + 1, "answer": answer})
            u = d["usage"]
            return schema.model_validate(answer), Usage("anthropic", model, purpose, u["input_tokens"], u["output_tokens"])
        raise RuntimeError(f"모델이 답하지 않았다: {why}")


def body_of(lines: list[list[str]]) -> str:
    out: list[str] = []
    for section, title in TITLES.items():
        mine = [f"- {body}" for s, status, _, body in lines if s == section and status == "active"]
        out += [f"## {title}", *mine] if mine else []
    return "\n".join(out)


def prepare(app: container.App, account: str, case: dict) -> None:
    before = datetime.now(UTC) - timedelta(days=30)
    with app.db.tx() as s:
        for section, status, origin, body in case.get("lines", []) if Line else []:
            s.add(Line(account=account, section=section, status=status, origin=origin, body=body, evidence_at=before))
            s.flush()
        if body := body_of(case.get("lines", [])):
            s.add(Brief(account=account, scope="shared", body=body, version=1))
        for kind, slug, title, current in case.get("pages", []):
            s.add(Page(account=account, profile=PROFILE, type=kind, slug=slug, title=title, summary=title, current=current))


def look(app: container.App, account: str) -> dict[str, Any]:
    """지금 공용 본문, 프로필 줄, 페이지 본문, 노트마다의 표시."""
    with app.db.tx() as s:
        shared = s.scalar(
            select(Brief.body).where(Brief.account == account, Brief.scope == "shared").order_by(Brief.version.desc()).limit(1)
        )
        lines = [
            [x.section, x.status, x.origin, x.body]
            for x in (s.scalars(select(Line).where(Line.account == account).order_by(Line.id)) if Line else ())
        ]
        pages = {
            f"{p.type}/{p.slug}": p.current
            for p in s.scalars(select(Page).where(Page.account == account, Page.status != "merged").order_by(Page.id))
        }
        marks = s.execute(
            select(Episode.id, EpisodeMark.outcome)
            .outerjoin(EpisodeMark, EpisodeMark.episode_id == Episode.id)
            .where(Episode.account == account)
            .order_by(Episode.id)
        ).all()
    return {"shared": shared or "", "lines": lines, "pages": pages, "marks": {i: outcome for i, outcome in marks}}


def judge(want: dict, before: dict, now: dict, new_ids: list[int]) -> tuple[list[str], list[str]]:
    """(프로필에서 틀린 것, 페이지에서 틀린 것)"""
    bad, pages_bad = [], []
    for status in ("active", "candidate", "replaced"):
        got = sum(x[1] == status for x in now["lines"])
        if got != want.get(status, got):
            bad.append(f"{status} {got}줄 (바라는 것 {want[status]})")
    for pattern, sections in want.get("up", []):
        hits = [x[0] for x in now["lines"] if x[1] == "active" and re.search(pattern, x[3])]
        if not hits:
            bad.append(f"없음: {pattern}")
        elif not all(re.fullmatch(sections, x) for x in hits):
            bad.append(f"구역 {hits}: {pattern}")
    bad += [f"있으면 안 됨: {p}" for p in want.get("not", []) if re.search(p, now["shared"])]
    if want.get("same") and now["shared"] != before["shared"]:
        bad.append("본문이 바뀜")
    text = "\n".join(now["pages"].values())
    pages_bad += [f"페이지에 없음: {p}" for p in want.get("pages", []) if not re.search(p, text)]
    pages_bad += [f"페이지에 남음: {p}" for p in want.get("pages_not", []) if re.search(p, text)]
    for i, mark in zip(new_ids, want.get("marks", []), strict=False):
        if now["marks"][i] != mark:
            pages_bad.append(f"노트 표시 {now['marks'][i]} (바라는 것 {mark})")
    return bad if Line else [], pages_bad


def misplaced(calls: list[dict], notes: list[int]) -> tuple[int, int]:
    """모델이 갈 곳을 (한 번도 적지 않은, 둘 이상 적은) 노트 수. 지시문은 정확히 한 곳이다. 적지 않은 노트는 드림이 보류한다."""
    placed: set[int] = set()
    twice = 0
    for c in calls:
        a = c["answer"]
        ids = [i for w in a["writes"] for i in set(w["episode_ids"])]
        ids += [k["episode_id"] for k in a["already_known"]] + a["kept"] + a["held"]
        twice += len({i for i in ids if ids.count(i) > 1})
        placed.update(ids)
    return len(set(notes) - placed), twice


def run_case(app: container.App, llm: ClaudeCli, case: dict, name: str) -> dict:
    llm.mine.calls = calls = []
    account = f"eval-{name}"
    prepare(app, account, case)
    out: dict[str, Any] = {"name": name, "kind": case["kind"], "set": case["set"], "bad": [], "pages_bad": [], "steps": []}
    days = len(case["dreams"])
    try:
        for n, want in enumerate(case["dreams"]):
            before = look(app, account)
            ids = [
                episodes.add_episode(
                    app,
                    account=account,
                    profile=PROFILE,
                    kind="note",
                    body=note["body"],
                    idempotency_key=f"{n}-{i}",
                    agent=flow_eval.AGENT,
                    repo=note.get("repo"),
                    session_id=note.get("session", f"s{n}"),
                    occurred_at=datetime.now(UTC) - timedelta(days=days - n),
                    origin=note["origin"],
                )[0]
                for i, note in enumerate(want["notes"])
            ]
            for _ in range(10):  # 페이지가 많으면 새 노트를 나눠 읽는다
                dream.run(app, account, PROFILE)
                now = look(app, account)
                if None not in now["marks"].values():
                    break
            bad, pages_bad = judge(want, before, now, ids)
            out["bad"] += [f"{n + 1}번째 드림: {b}" for b in bad]
            out["pages_bad"] += [f"{n + 1}번째 드림: {b}" for b in pages_bad]
            out["steps"].append(now)
    except Exception as e:  # 답을 받지 못한 사례는 맞은 것도 틀린 것도 아니다
        out["error"] = repr(e)[:500]
        return out
    finally:
        out["calls"] = calls
    marks = list(now["marks"].values())
    out |= {"notes": len(marks), "held": marks.count("held"), "unread": marks.count(None)}
    out["omitted"], out["twice"] = misplaced(calls, list(now["marks"]))
    if needles := case.get("needles"):
        text = "\n".join(now["pages"].values())
        out["facts"], out["lost"] = len(needles), [x for x in needles if x not in text]
    return out


def fact_case() -> dict:
    """흐름 평가의 사실을 노트로 넣는 사례. 업무 사실뿐이라 프로필은 비어 있어야 한다."""
    cases = flow_eval.load_cases()
    where = {ln["uuid"]: s for s in cases.sessions for ln in s.lines}
    dreams = []
    for sessions in cases.rounds():
        notes = [
            {"body": f.body, "origin": "inferred", "repo": where[f.line].repo, "session": where[f.line].id}
            for f in cases.facts
            if where[f.line] in sessions
        ]
        dreams.append({"notes": notes, "active": 0, "candidate": 0})
    return {"kind": "사실 여럿", "set": "facts", "needles": [f.needle for f in cases.facts], "dreams": dreams}


def report(runs: list[dict]) -> str:
    done = [r for r in runs if "error" not in r]
    asked = [c for r in runs for c in r["calls"]]
    out = [
        f"코드 {Path(folio_memory_server.__file__).parent} · 드림 지시문 {hashlib.sha256(prompts.DREAM_SYSTEM.encode()).hexdigest()[:12]}",
        f"실제 모델 {sorted({m for c in asked for m in c['models']})} · 부른 횟수 {len(asked)} (다시 부른 것 {sum(c['tries'] > 1 for c in asked)})"
        f" · 답을 받지 못한 사례 {len(runs) - len(done)}",
        "",
        "상황 | 묶음 | 프로필 맞음 | 페이지 맞음",
    ]
    for kind, part in dict.fromkeys((r["kind"], r["set"]) for r in runs):
        mine = [r for r in done if (r["kind"], r["set"]) == (kind, part)]
        mark = f"{sum(not r['bad'] for r in mine)}/{len(mine)}" if Line else "-"
        out.append(f"{kind} | {part} | {mark} | {sum(not r['pages_bad'] for r in mine)}/{len(mine)}")
    total = sum(r["notes"] for r in done)
    facts, lost = sum(r.get("facts", 0) for r in done), sum(len(r.get("lost", [])) for r in done)
    if Line:
        out.append(f"\n프로필 맞음 {sum(not r['bad'] for r in done)}/{len(done)}")
    out.append(
        f"페이지: 사실 {facts - lost}/{facts} 남음 · 보류 {sum(r['held'] for r in done)}/{total}"
        f" (그 가운데 모델이 갈 곳을 적지 않은 것 {sum(r['omitted'] for r in done)})"
        f" · 갈 곳을 둘 적은 노트 {sum(r['twice'] for r in done)}/{total} · 못 읽은 노트 {sum(r['unread'] for r in done)}/{total}"
    )
    for r in runs:
        if r["bad"] or r["pages_bad"] or r.get("lost") or "error" in r:
            out.append(f"\n✗ {r['kind']} ({r['name']}): {r.get('error') or r['bad'] + r['pages_bad'] + r.get('lost', [])}")
            out += [f"    {' · '.join(x)}" for x in (r["steps"][-1]["lines"] if r["steps"] else [])]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--times", type=int, default=3, help="사례마다 돌리는 횟수")
    ap.add_argument("--set", choices=("tune", "hold", "facts"), action="append", help="이 묶음만 (여러 번 쓸 수 있다)")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--parallel", type=int, default=6)
    ap.add_argument("--json", type=Path, help="사례마다의 결과와 모델의 답을 이 파일로")
    a = ap.parse_args()
    cases = [*json.loads(CASES.read_text("utf-8"))["cases"], fact_case()]
    todo = [(c, f"{i}-{t}") for t in range(a.times) for i, c in enumerate(cases) if not a.set or c["set"] in a.set]
    with flow_eval.temp_database() as url, tempfile.TemporaryDirectory() as cwd:
        app = flow_eval.build_app(url, real=False)
        app.llm = llm = ClaudeCli(a.model, cwd)
        try:
            with ThreadPoolExecutor(a.parallel) as ex:
                runs = list(ex.map(lambda x: run_case(app, llm, *x), todo))
        finally:
            app.close()
    print(report(runs))
    if a.json:
        a.json.write_text(json.dumps(runs, ensure_ascii=False, indent=1), "utf-8")
    return 1 if any("error" in r for r in runs) else 0


if __name__ == "__main__":
    sys.exit(main())
