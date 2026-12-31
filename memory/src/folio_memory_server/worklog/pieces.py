"""대화의 줄 → 조각 (한 대화에서 한 일 하나). AI는 무슨 일이었는지만 적고, 시각·저장소·PR 번호는 코드가 근거 줄에서 정한다."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable
from datetime import UTC
from itertools import groupby
from typing import Any

from folio_memory_server.providers.base import InputTooLong, OutputTruncated, Usage
from folio_memory_server.providers.llm.prompting import work_head, work_line
from folio_memory_server.providers.llm.schemas import WorkPiece
from folio_memory_server.shared import metering
from folio_memory_server.shared.app import App
from folio_memory_server.worklog import clock, store

# 저장하는 글의 한도. 답 모양에는 한도가 없다: 글 하나가 길다고 하루가 통째로 실패하지 않게 여기서 자른다
TITLE, DETAIL, SUMMARY, ITEM, ITEMS = 80, 400, 200, 120, 8

# PR·이슈 번호를 적는 꼴. 근거와 답에서 꼴이 달라도 같은 번호로 본다. 개수(PR 3개)·때(PR 12월)·버전(PR 0.3.0)은 번호가 아니다
_N = r"\d+(?!\d|\.\d|[개건차회명년월일시분초종곳]|가지|단계|\s(?:개|건)(?![가-힣]))"
_NUMBER = re.compile(
    r"(?<![a-z])(?:PR|pull request|이슈|issue)s?[\s:(-]{0,5}(?:번호\s?|[a-z]+\s+(?:--[a-z]+\s+){0,3})?"  # PR 12 · PR 번호 12 · gh pr merge --squash 12
    rf"#?{_N}(?:번?(?:,|·|와|과|이?랑)\s*#?{_N})*"  # PR 12, 13
    rf"|(?<!\d){_N}번\s*(?:PR|이슈)"
    r"|(?:#|/pulls?/|/issues/)\d+",
    re.I,
)


def short(text: str, limit: int) -> str:
    text = " ".join(text.replace("\x00", "").split())  # JSONB는 NUL 글자를 담지 못한다
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def short_list(texts: Iterable[str], refs: set[str] | None = None) -> list[str]:
    """짧은 글의 목록. refs(근거에 나온 번호)를 주면 거기 없는 PR·이슈 번호가 든 글을 뺀다."""
    cut = (short(x, ITEM) for x in texts)
    return list(dict.fromkeys(t for t in cut if t and (refs is None or _numbers(t) <= refs)))[:ITEMS]


def summary(texts: Iterable[str]) -> str:
    """요약 한 줄. 반으로 나눠 물었으면 답마다 하나씩이라 이어 붙인다."""
    return short(". ".join(t for t in (x.strip().rstrip(".") for x in texts) if t), SUMMARY)


def _numbers(text: str) -> set[str]:
    return {n for found in _NUMBER.finditer(text) for n in re.findall(r"\d+", found[0])}


def in_halves[T, R](
    app: App, ask: Callable[[list[T]], tuple[R, Usage | None]], items: list[T], account: str, profile: str, job_id: int | None
) -> list[tuple[list[T], R, Usage | None]]:
    """AI에게 묻고 (보낸 것, 답, 사용량)을 준다. 답이 잘리거나 입력이 길다고 거절되면 반으로 나눠 다시 묻는다.

    같은 크기로 다시 보내면 또 같은 답이 온다. 하나뿐이면 더 줄일 수 없어 그대로 올린다."""
    try:
        out, usage = ask(items)
    except (OutputTruncated, InputTooLong) as e:
        if isinstance(e, OutputTruncated):  # 잘린 답은 돈이 나갔다. 거절된 요청은 사용량이 없다
            with app.db.tx() as s:
                metering.record_usage(s, e.usage, account, profile, job_id)
        if len(items) == 1:
            raise
        mid = len(items) // 2
        return [x for half in (items[:mid], items[mid:]) for x in in_halves(app, ask, half, account, profile, job_id)]
    with app.db.tx() as s:
        metering.record_usage(s, usage, account, profile, job_id)
    return [(items, out, usage)]


def batches(lines: list[dict], budget: int) -> list[list[dict]]:
    """글자 예산에 드는 묶음으로 나눈다. 대화는 통째로 넣고, 예산보다 긴 대화만 쪼갠다."""
    out: list[list[dict]] = []
    used = talks = 0
    for _, group in groupby(lines, key=lambda ln: ln["conversation"]):
        talk = list(group)
        sizes = [len(work_line(ln)) + 1 for ln in talk]  # 줄바꿈까지
        head = len(work_head(talks + 1, talk[0])) + 1
        if not out or used + head + sum(sizes) > budget:
            out.append([])
            used = talks = 0
        used, talks = used + head, talks + 1
        for ln, size in zip(talk, sizes, strict=True):
            if out[-1] and used + size > budget:
                out.append([])
                used, talks = head, 1
            out[-1].append(ln)
            used += size
    return out


def _runs(ids: list[int], mine: set[int]) -> list[list[int]]:
    """근거 줄을 처음과 끝의 구간으로. 대화에서 그 사이에 있던 다른 줄은 구간을 끊는다."""
    runs = [list(run) for inside, run in groupby(sorted(ids), key=mine.__contains__) if inside]
    return [[run[0], run[-1]] for run in runs]


def _pieces(x: WorkPiece, sent: list[dict]) -> list[dict[str, Any]]:
    """AI의 답 하나 → 저장할 조각. 보낸 줄 가운데 근거가 하나도 없으면 버린다.

    조각은 한 대화의 일이다. 답이 여러 대화에 걸치면 대화마다 하나씩 만든다: 하루로 합칠 때 다시 한 줄이 된다.
    그런 조각의 글에는 다른 대화의 말도 담겨 있어 also에 그 대화들을 적는다: 한쪽을 통째로 가리면 함께 다시 읽는다."""
    spans = [sorted((span.first, span.last)) for span in x.spans]
    found = [ln for ln in sent if any(first <= ln["n"] <= last for first, last in spans)]
    if not short(x.title, TITLE):
        return []
    talks = {c: list(lines) for c, lines in groupby(found, key=lambda ln: ln["conversation"])}
    return [_piece(x, sent, lines) | ({"also": [o for o in talks if o != c]} if len(talks) > 1 else {}) for c, lines in talks.items()]


def _piece(x: WorkPiece, sent: list[dict], lines: list[dict]) -> dict[str, Any]:
    """lines: 이 일의 근거가 된 한 대화의 줄."""
    session = lines[0]["conversation"]
    by_number = {ln["n"]: ln for ln in lines}
    refs: set[str] = set().union(*(_numbers(ln["text"]) for ln in lines))  # 요청에서 잘라 낸 가운데까지, 원래 글에서 찾는다
    steps = [(by_number[step.line]["when"], short(step.text, ITEM)) for step in x.steps if step.line in by_number]
    repos = Counter(ln["repo"] for ln in lines if ln["repo"])
    return {
        "session": session,
        "repo": repos.most_common(1)[0][0] if repos else None,
        "sources": sources({"tool": ln["tool"], "agent": ln["agent"]} for ln in lines),
        "title": short(x.title, TITLE),
        "detail": short(x.detail, DETAIL),
        "outputs": short_list(x.outputs, refs),
        "is_done": x.is_done,
        "todos": short_list(x.todos),
        "decisions": short_list(x.decisions),
        "steps": [{"at": at.astimezone(UTC).isoformat(), "text": t} for at, t in sorted(steps) if t and _numbers(t) <= refs][:ITEMS],
        "lines": _runs([ln["id"] for ln in sent if ln["conversation"] == session], {ln["id"] for ln in lines}),
        "blocks": store.dump_blocks(clock.blocks(ln["when"] for ln in lines)),
        "refs": sorted(refs),
    }


def sources(found: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """누가 했나 (도구와 에이전트), 나온 차례로 한 번씩."""
    return list({(x["tool"], x["agent"]): x for x in found if x["tool"] or x["agent"]}.values())


def make(app: App, lines: list[dict], account: str, profile: str, job_id: int | None) -> list[dict[str, Any]]:
    """줄 묶음 하나에서 조각을 뽑는다."""
    answers = in_halves(app, app.llm.work_pieces, lines, account, profile, job_id)
    return [p for sent, out, _ in answers for x in out.pieces for p in _pieces(x, sent)]
