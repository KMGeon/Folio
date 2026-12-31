"""드림 평가: 지어낸 노트로 드림을 실제 모델로 돌려, 나 프로필과 페이지가 규칙대로 남는지 센다.

    uv run python scripts/dream_eval.py                       # 상황마다 3번, 임시 Postgres 컨테이너, 드림 기본 모델
    uv run python scripts/dream_eval.py --set hold --times 5  # 지시문을 고칠 때 보지 않는 사례만
    uv run python scripts/dream_eval.py --area pages          # 페이지 사례만 (profile: 나 프로필 사례만, review: 돌아보기 사례만)
    uv run python scripts/dream_eval.py --only '꽉 찬|종류'     # 상황 이름이 맞는 사례만
    uv run python scripts/dream_eval.py --json 결과.json       # 모델의 답까지 파일로

모델은 로그인된 `claude` 명령(구독)으로 부른다. API 키는 쓰지 않는다. 모델의 답은 실제 드림(pages/dream.py)이 받아 판정하고 저장한다.

사례는 scripts/dream_eval_cases.json(나 프로필), scripts/dream_eval_page_cases.json(페이지),
scripts/dream_eval_review_cases.json(돌아보기)에 있다. 모두 지어낸 자료다.
- `set`: tune은 지시문을 고칠 때 보는 사례, hold는 고친 지시문이 처음 보는 말에도 맞는지 보는 사례. 지시문은 tune만 보고 고친다.
- `lines`: 미리 있는 프로필 줄 [구역, 상태, 출처, 본문].
- 미리 있는 페이지: `pages`([종류, slug, 제목, 본문]. 본문은 글 하나나 줄의 목록), `use`([선반 이름, 글자 수]: 페이지 사례 파일의 `shelf`에서 그 글자 수까지 앞에서부터),
  `library`(true면 `library`의 페이지 24장을 모두 둔다. 페이지가 15장을 넘어 본문이 다 보이지 않는 상황이 된다).
  미리 둔 페이지는 운영처럼 색인한다 (가짜 임베딩. 가까운 페이지는 글자가 겹치는 만큼으로 정해진다).
  `hide`(페이지 이름 목록: 이 페이지들은 어느 노트와도 가깝지 않은 것으로 쳐서, 처음 물을 때 본문 없이 제목과 요약만 보인다).
- `dreams`: 차례로 돌리는 드림. `notes`의 `session`을 적지 않으면 드림마다 다른 세션이다.
  프로필: `active`·`candidate`·`replaced`(그 상태의 줄 수), `up`(본문에 있어야 하는 줄 [정규식, 구역]), `not`(본문에 없어야 하는 정규식),
  `same`(본문이 그대로).
  페이지: `pages`·`pages_not`(페이지 본문에 있어야·없어야 하는 정규식), `marks`(노트마다 used·kept),
  `where`([정규식, 페이지 이름 정규식]: 그 글이 그 이름의 페이지에 있어야 한다. 종류와 slug를 함께 본다),
  `new_pages`([적어도, 많아도]: 이 드림이 새로 만든 페이지 수),
  `intact`(true면 드림 전에 있던 줄이 드림 뒤 어느 페이지에든 남아야 한다. `pages_not`과 `changing`에 맞는 줄은 뺀다),
  `changing`(이번 노트가 고쳐도 되는 줄의 정규식. 노트가 옛 줄에 말을 보태거나 다시 확인해 주면 그 줄의 글과 날짜가 바뀐다),
  `rounds`(보류한 노트를 다음 날의 드림이 다시 읽는 것까지 모두 몇 번 돌리나. 처음 값 1).
  돌아보기: `review`(이 차례는 노트 없이 돌아보기(pages/review.py)를 돌린다. 값은 많아도 몇 번 돌리나. 돌아볼 페이지가 없으면 그 전에 멈춘다),
  `count`([페이지 이름 정규식, 장 수]: 그 이름의 페이지가 꼭 그만큼 남아야 한다), `gone`(남아 있으면 안 되는 페이지 이름 정규식),
  `once`(그 글이 든 줄이 모든 페이지를 통틀어 꼭 하나여야 하는 정규식), `untouched`(true면 어느 페이지도 바뀌면 안 된다).

줄이 남았는지는 세 가지로 센다: 그대로(글자까지 같다), 글만 바뀜(그 줄의 값이 한 줄에 모두 남았다), 사라짐.
값은 숫자, 영문 낱말, `백틱` 안의 글이다. 값이 없는 줄은 글이 75% 넘게 같은 줄이 있으면 남은 것으로 본다.

페이지는 흐름 평가(flow_eval_cases.json)의 사실도 노트로 넣어, needle이 페이지에 남는지 함께 센다.

옛 지시문과 견주려면 옛 코드를 풀어 PYTHONPATH로 앞에 둔다. 프로필 줄이 없는 코드에서는 페이지 쪽만 센다.

    git archive <커밋> memory/src memory/sdk/src | tar -x -C <폴더>
    PYTHONPATH=<폴더>/memory/src:<폴더>/memory/sdk/src uv run python scripts/dream_eval.py
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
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
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import flow_eval  # 같은 폴더의 scripts/flow_eval.py
from pydantic import BaseModel
from sqlalchemy import select

import folio_memory_server
from folio_memory_server import config, container
from folio_memory_server.db import models
from folio_memory_server.db.models import Brief, Episode, EpisodeMark, Page
from folio_memory_server.ingest import chunks, episodes
from folio_memory_server.pages import dream
from folio_memory_server.providers.base import Usage
from folio_memory_server.providers.llm import prompts
from folio_memory_server.providers.llm.prompting import PromptLLM, strict_schema

try:
    from folio_memory_server.pages import review
except ImportError:  # 옛 코드에는 돌아보기가 없다. 그때는 돌아보기 사례를 빼고 센다
    review = None

CASES = Path(__file__).with_name("dream_eval_cases.json")
PAGE_CASES = Path(__file__).with_name("dream_eval_page_cases.json")
REVIEW_CASES = Path(__file__).with_name("dream_eval_review_cases.json")
PROFILE = "personal"
MODEL = config.Settings.model_fields["dream_model"].default
TITLES = {"me": "나", "preference": "선호", "correction": "교정받은 것"}
TRIES = 3  # 명령이 답을 주지 못했을 때(한도·끊김) 다시 부르는 횟수까지
# 다음 날의 드림처럼 보류한 노트를 다시 읽힌다. 옛 코드에는 이 인자가 없다 (그때는 드림마다 보류를 다시 읽었다)
NEXT_DAY: dict[str, Any] = {"reread_held": True} if "reread_held" in inspect.signature(dream.run).parameters else {}
SAME_TEXT = 0.75  # 값이 없는 줄이 남았다고 보는 글의 같은 정도
_VALUE = re.compile(r"`[^`]+`|[A-Za-z_/<][A-Za-z0-9_./<>+-]{2,}|\d[\d,.:]*\d|\d")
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
            u = d["usage"]
            read = u["input_tokens"] + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
            self.mine.calls.append(
                {
                    "models": list(d["modelUsage"]),
                    "session": d["session_id"],
                    "tries": i + 1,
                    "answer": answer,
                    "in": read,
                    "out": u["output_tokens"],
                    "asked": len(user),
                }
            )
            return schema.model_validate(answer), Usage("anthropic", model, purpose, read, u["output_tokens"])
        raise RuntimeError(f"모델이 답하지 않았다: {why}")


def body_of(lines: list[list[str]]) -> str:
    out: list[str] = []
    for section, title in TITLES.items():
        mine = [f"- {body}" for s, status, _, body in lines if s == section and status == "active"]
        out += [f"## {title}", *mine] if mine else []
    return "\n".join(out)


HIDDEN: dict[str, set[str]] = {}  # 계정 → 처음 물을 때 본문을 보여 주지 않을 페이지 이름 (사례의 hide)


def hide_pages() -> None:
    """드림이 노트마다 가까운 페이지를 고를 때 HIDDEN의 페이지를 빼게 한다 (한 번만 부른다).

    가짜 임베딩은 글자가 겹치면 가깝다고 보아, 사례가 바라는 "본문이 안 보이는 페이지"를 저절로 만들기 어렵다."""
    real = dream._near_pages

    def near(s, account: str, profile: str, episode_ids: list[int]) -> dict[int, set[int]]:
        out = real(s, account, profile, episode_ids)
        names = HIDDEN.get(account)
        if not names:
            return out
        gone = {p.id for p in s.scalars(select(Page).where(Page.account == account)) if f"{p.type}/{p.slug}" in names}
        return {e: pages - gone for e, pages in out.items()}

    dream._near_pages = near


def cut(lines: list[str], chars: int) -> str:
    """앞에서부터 그 글자 수까지의 줄. 끝에 남은 제목 줄은 뺀다."""
    out: list[str] = []
    for line in lines:
        if len("\n".join([*out, line])) > chars:
            break
        out.append(line)
    while out and out[-1].startswith("#"):
        out.pop()
    return "\n".join(out)


def stocked(case: dict, shelf: dict, library: list[dict]) -> list[dict]:
    """사례가 미리 두는 페이지: type, slug, title, summary, current."""
    out = [
        {"type": t, "slug": slug, "title": title, "summary": title, "current": current if isinstance(current, str) else "\n".join(current)}
        for t, slug, title, current in case.get("pages", [])
    ]
    for name, chars in case.get("use", []):
        page = shelf[name]
        out.append({**{k: page[k] for k in ("type", "slug", "title", "summary")}, "current": cut(page["lines"], chars)})
    for page in library if case.get("library") else []:
        out.append({**{k: page[k] for k in ("type", "slug", "title", "summary")}, "current": "\n".join(page["lines"])})
    return out


def prepare(app: container.App, account: str, case: dict, pages: list[dict]) -> None:
    before = datetime.now(UTC) - timedelta(days=30)
    texts = [chunks.page_chunk_texts(p) for p in pages]
    vecs, _ = app.embedder.embed([t for ts in texts for t in ts], "document") if pages else ([], None)
    with app.db.tx() as s:
        for section, status, origin, body in case.get("lines", []) if Line else []:
            s.add(Line(account=account, section=section, status=status, origin=origin, body=body, evidence_at=before))
            s.flush()
        if body := body_of(case.get("lines", [])):
            s.add(Brief(account=account, scope="shared", body=body, version=1))
        k = 0
        for page, ts in zip(pages, texts, strict=True):
            row = Page(account=account, profile=PROFILE, **page)
            s.add(row)
            s.flush()
            chunks.insert_chunks(
                s,
                account=account,
                profile=PROFILE,
                source_type="page",
                source_id=row.id,
                texts=ts,
                vectors=vecs[k : k + len(ts)],
                model=app.embedder.model,
            )
            k += len(ts)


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


def facts(text: str) -> list[str]:
    """본문에서 사실이 담긴 줄 (제목 줄과 빈 줄은 빼고, 빈칸은 하나로)."""
    return [" ".join(x.split()) for x in text.splitlines() if x.strip() and not x.lstrip().startswith("#")]


def values(line: str) -> set[str]:
    """줄의 값: 숫자, 영문 낱말, `백틱` 안의 글."""
    return set(_VALUE.findall(line))


def survival(before: dict[str, str], now: dict[str, str], changing: list[str]) -> dict[str, list[str]]:
    """드림 전에 있던 줄이 드림 뒤 어느 페이지에든 남았나: same(그대로) · reworded(글만 바뀜) · lost(사라짐).

    changing: 이번 드림이 바꾸는 줄의 정규식. 맞는 줄은 세지 않는다."""
    after = [x for text in now.values() for x in facts(text)]
    exact, valued = set(after), [values(x) for x in after]
    out: dict[str, list[str]] = {"same": [], "reworded": [], "lost": []}
    for line in (x for text in before.values() for x in facts(text)):
        if any(re.search(p, line) for p in changing):
            continue
        if line in exact:
            out["same"].append(line)
            continue
        mine = values(line)
        if mine:
            kept = any(mine <= v for v in valued)
        else:
            kept = any(SequenceMatcher(None, line, x).ratio() >= SAME_TEXT for x in after)
        out["reworded" if kept else "lost"].append(line)
    return out


def judge_pages(want: dict, before: dict[str, str], now: dict[str, str]) -> tuple[list[str], dict[str, Any]]:
    """페이지가 놓인 곳·새 페이지 수·옛 줄 보존에서 틀린 것과, 센 값."""
    bad: list[str] = []
    for pattern, name in want.get("where", []):
        homes = [k for k, text in now.items() if re.search(pattern, text)]
        if not homes:
            bad.append(f"페이지에 없음: {pattern}")
        elif not any(re.fullmatch(name, k) for k in homes):
            bad.append(f"{pattern}: {homes}에 있음 (바라는 곳 {name})")
    for name, n in want.get("count", []):
        got = sorted(k for k in now if re.fullmatch(name, k))
        if len(got) != n:
            bad.append(f"{name} 페이지 {len(got)}장 {got} (바라는 것 {n}장)")
    bad += [f"남아 있으면 안 되는 페이지: {k}" for name in want.get("gone", []) for k in now if re.fullmatch(name, k)]
    for pattern in want.get("once", []):
        hits = [x for text in now.values() for x in facts(text) if re.search(pattern, x)]
        if len(hits) != 1:
            bad.append(f"{pattern}: {len(hits)}줄 (바라는 것 1줄) {hits}")
    if want.get("untouched"):
        bad += [f"바뀐 페이지: {k}" for k in sorted(set(before) | set(now)) if before.get(k) != now.get(k)]
    made = sorted(set(now) - set(before))
    seen: dict[str, Any] = {"made": made}
    if "new_pages" in want:
        low, high = want["new_pages"]
        seen["made_ok"] = low <= len(made) <= high
        if not seen["made_ok"]:
            bad.append(f"새 페이지 {len(made)}장 {made} (바라는 것 {low}~{high}장)")
    if want.get("intact"):
        lines = survival(before, now, [*want.get("pages_not", []), *want.get("changing", [])])
        seen["lines"] = lines
        bad += [f"사라진 줄: {x}" for x in lines["lost"]]
    return bad, seen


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
        if "writes" not in a:  # 돌아보기의 답: 노트를 다루지 않는다
            continue
        ids = [i for w in a["writes"] for i in set(w["episode_ids"])]
        ids += [k["episode_id"] for k in [*a["already_known"], *a.get("need_body", [])]] + a["kept"] + a["held"]
        twice += len({i for i in ids if ids.count(i) > 1})
        placed.update(ids)
    return len(set(notes) - placed), twice


def run_case(app: container.App, llm: Any, case: dict, name: str, shelf: dict, library: list[dict]) -> dict:
    """llm: 부른 기록을 `mine.calls`에 남기는 모델 (ClaudeCli)."""
    llm.mine.calls = calls = []
    account = f"eval-{name}"
    prepare(app, account, case, stocked(case, shelf, library))
    HIDDEN[account] = set(case.get("hide", []))
    out: dict[str, Any] = {"name": name, "kind": case["kind"], "set": case["set"], "area": case["area"]}
    out |= {"bad": [], "pages_bad": [], "steps": [], "seen": [], "reviews": []}
    days = len(case["dreams"])
    now = look(app, account)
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
                for i, note in enumerate(want.get("notes", []))
            ]
            for _ in range(10 if ids else 0):  # 페이지가 많으면 새 노트를 나눠 읽는다
                dream.run(app, account, PROFILE)
                now = look(app, account)
                if None not in now["marks"].values():
                    break
            for _ in range(want.get("review", 0)):
                done = review.run(app, account, PROFILE)
                out["reviews"].append({k: done[k] for k in ("pages_seen", "pages_changed", "cards", "pages_left")})
                now = look(app, account)
                if not done["pages_left"]:
                    break
            for _ in range(want.get("rounds", 1) - 1):  # 보류한 노트를 다음 드림이 다시 읽는다
                if "held" not in now["marks"].values():
                    break
                dream.run(app, account, PROFILE, **NEXT_DAY)
                now = look(app, account)
            bad, pages_bad = judge(want, before, now, ids)
            more, seen = judge_pages(want, before["pages"], now["pages"])
            pages_bad += more
            out["seen"].append(seen)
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


def load_cases() -> tuple[list[dict], dict, list[dict]]:
    """(사례, 선반, 서재). 사례마다 area를 붙인다: 나 프로필은 profile, 페이지와 흐름 평가의 사실은 pages, 돌아보기는 review."""
    pages = json.loads(PAGE_CASES.read_text("utf-8"))
    cases = [
        *({**c, "area": "profile"} for c in json.loads(CASES.read_text("utf-8"))["cases"]),
        *({**c, "area": "pages"} for c in pages["cases"]),
        {**fact_case(), "area": "pages"},
        *({**c, "area": "review"} for c in (json.loads(REVIEW_CASES.read_text("utf-8"))["cases"] if review else [])),
    ]
    return cases, pages["shelf"], pages["library"]


DREAM_KEYS = {"notes", "active", "candidate", "replaced", "up", "not", "same", "pages", "pages_not", "marks", "where", "new_pages"}
DREAM_KEYS |= {"intact", "changing", "rounds", "review", "count", "gone", "once", "untouched"}


def problems(cases: list[dict], shelf: dict, library: list[dict]) -> list[str]:
    """사례가 재려는 것을 잴 수 있는 모양인지 본다. 틀린 사례는 조용히 틀린 숫자가 된다."""
    out: list[str] = []
    if len(library) <= dream.FULL_PAGES:
        out.append(f"서재가 {len(library)}장이다: 본문이 다 보이지 않으려면 {dream.FULL_PAGES}장을 넘어야 한다")
    for i, c in enumerate(cases):
        name = f"{i}번 {c['kind']}({c['set']})"
        pages = stocked({**c, "use": [u for u in c.get("use", []) if u[0] in shelf]}, shelf, library)
        out += [f"{name}: 선반에 없는 페이지 {u[0]}" for u in c.get("use", []) if u[0] not in shelf]
        keys = [f"{p['type']}/{p['slug']}" for p in pages]
        out += [f"{name}: hide에 적은 {k}는 미리 둔 페이지가 아니다" for k in c.get("hide", []) if k not in keys]
        if c.get("hide") and len(pages) <= dream.FULL_PAGES:
            out.append(f"{name}: hide는 페이지가 {dream.FULL_PAGES}장을 넘을 때만 쓴다 (그보다 적으면 드림이 모든 본문을 보여 준다)")
        out += [f"{name}: 같은 페이지를 두 번 둔다 {k}" for k in sorted({k for k in keys if keys.count(k) > 1})]
        out += [
            f"{name}: {p['slug']} 본문이 {len(p['current']):,}자다 (한도 {dream.MAX_CURRENT:,}자)"
            for p in pages
            if len(p["current"]) > dream.MAX_CURRENT
        ]
        for n, d in enumerate(c["dreams"]):
            out += [f"{name} {n + 1}번째 드림: 모르는 칸 {k}" for k in sorted(set(d) - DREAM_KEYS)]
            if "marks" in d and len(d["marks"]) != len(d.get("notes", [])):
                out.append(f"{name} {n + 1}번째 드림: marks는 노트마다 하나씩 적는다")
            if not d.get("notes") and not d.get("review"):
                out.append(f"{name} {n + 1}번째 드림: notes도 review도 없어 할 일이 없다")
            patterns = [*d.get("pages", []), *d.get("pages_not", []), *d.get("not", []), *d.get("changing", [])]
            patterns += [*d.get("gone", []), *d.get("once", []), *(name for name, _ in d.get("count", []))]
            patterns += [x for pair in [*d.get("where", []), *d.get("up", [])] for x in pair]
            for pattern in patterns:
                try:
                    re.compile(pattern)
                except re.error as e:
                    out.append(f"{name} {n + 1}번째 드림: 정규식이 틀렸다 {pattern} ({e})")
    return out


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
        mine = [r for r in done if r["area"] == "profile"]
        out.append(f"\n프로필 맞음 {sum(not r['bad'] for r in mine)}/{len(mine)}")
    mine = [r for r in done if r["area"] == "pages"]
    out.append(f"페이지 사례 맞음 {sum(not r['pages_bad'] for r in mine)}/{len(mine)}")
    if mine := [r for r in done if r["area"] == "review"]:
        looks = [x for r in mine for x in r["reviews"]]
        out.append(
            f"돌아보기 사례 맞음 {sum(not r['pages_bad'] for r in mine)}/{len(mine)}"
            f" · 돌아본 횟수 {len(looks)} · 고친 페이지 {sum(x['pages_changed'] for x in looks)} · 카드 {sum(x['cards'] for x in looks)}"
        )
    seen = [x for r in done for x in r["seen"]]
    lines = {k: sum(len(x["lines"][k]) for x in seen if "lines" in x) for k in ("same", "reworded", "lost")}
    made = [x["made_ok"] for x in seen if "made_ok" in x]
    out.append(
        f"옛 줄 {sum(lines.values())}개: 그대로 {lines['same']} · 글만 바뀜 {lines['reworded']} · 사라짐 {lines['lost']}"
        f" · 새 페이지 수가 바란 것과 다른 드림 {made.count(False)}/{len(made)}"
    )
    if asked:
        out.append(
            f"부른 한 번에 평균: 요청 글 {sum(c['asked'] for c in asked) // len(asked):,}자"
            f" · 입력 {sum(c['in'] for c in asked) // len(asked):,}토큰 · 출력 {sum(c['out'] for c in asked) // len(asked):,}토큰"
        )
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
    ap.add_argument("--area", choices=("profile", "pages", "review"), help="나 프로필 · 페이지 · 돌아보기 사례 가운데 하나만")
    ap.add_argument("--only", help="상황 이름이 이 정규식에 맞는 사례만")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--parallel", type=int, default=6)
    ap.add_argument("--json", type=Path, help="사례마다의 결과와 모델의 답을 이 파일로")
    a = ap.parse_args()
    cases, shelf, library = load_cases()
    if wrong := problems(cases, shelf, library):
        print("\n".join(wrong), file=sys.stderr)
        return 2
    todo = [
        (c, f"{i}-{t}")
        for t in range(a.times)
        for i, c in enumerate(cases)
        if (not a.set or c["set"] in a.set) and (not a.area or c["area"] == a.area) and (not a.only or re.search(a.only, c["kind"]))
    ]
    with flow_eval.temp_database() as url, tempfile.TemporaryDirectory() as cwd:
        app = flow_eval.build_app(url, real=False)
        app.llm = llm = ClaudeCli(a.model, cwd)
        hide_pages()
        try:
            with ThreadPoolExecutor(a.parallel) as ex:
                runs = list(ex.map(lambda x: run_case(app, llm, x[0], x[1], shelf, library), todo))
        finally:
            app.close()
    print(report(runs))
    if a.json:
        a.json.write_text(json.dumps(runs, ensure_ascii=False, indent=1), "utf-8")
    return 1 if any("error" in r for r in runs) else 0


if __name__ == "__main__":
    sys.exit(main())
