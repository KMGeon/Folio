"""옮기기: 사람이 쓴 공용 브리프를 나 프로필의 첫 줄들로 바꾼다 (`folio-memory-server profile-seed`).

모델은 미리보기에서 한 번만 부른다. 그 답을 계획(Plan)으로 남기고, 반영은 계획에 적힌 것만 쓴다.
반영하기 전까지 드림은 그 브리프를 바꾸지 않는다. 옮긴 뒤에도 이전 판은 memory_briefs에 남는다."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Brief, Page
from folio_memory_server.pages import briefs, profile_lines, profile_store
from folio_memory_server.pages.profile_lines import Line
from folio_memory_server.pages.schemas import SHARED
from folio_memory_server.providers.base import OutputTruncated
from folio_memory_server.providers.llm.schemas import PROFILE_LIMIT, PROFILE_LINE_MAX, ProfileSeed
from folio_memory_server.shared import metering
from folio_memory_server.shared.app import App


class SeedError(RuntimeError):
    """옮길 수 없다. 아무것도 쓰지 않았다."""


class Report(BaseModel):
    """원본 줄마다 어디로 갔나. 줄은 원본 그대로다."""

    body: str  # 옮긴 뒤의 나 프로필
    rules: list[str]
    dropped: list[str]
    left: list[str]
    demoted: list[str]


class Plan(BaseModel):
    """미리보기 하나. 반영할 때 원본이 그대로인지 source로 확인한다."""

    account: str
    source: str
    seed: ProfileSeed
    report: Report


def preview(app: App, account: str) -> Plan:
    """모델에 물어 계획을 만든다. 아무것도 쓰지 않는다."""
    with app.db.tx() as s:
        brief, page = _read(s, account)
    source, asked = _numbered(brief, page)
    if not source:
        raise SeedError(
            f"계정 {account}: 옮길 글이 없습니다. 계정 이름이 맞는지 확인해 주세요. 공용 브리프가 비어 있으면 드림이 알아서 채웁니다"
        )
    seed = _ask(app, account, asked)
    return Plan(account=account, source=_fingerprint(brief, page), seed=seed, report=_place(seed, brief, page)[1])


def apply(app: App, account: str, plan: Plan) -> None:
    """미리 본 것을 그대로 쓴다. 모델을 부르지 않는다."""
    if plan.account != account:
        raise SeedError(f"계정 {account}: 이 계획은 계정 {plan.account}의 것입니다")
    with app.db.tx() as s:
        briefs.lock(s, account, SHARED)
        brief, page = _read(s, account)
        if _fingerprint(brief, page) != plan.source:
            raise SeedError(f"계정 {account}: 그사이 공용 브리프나 본인 페이지가 바뀌었습니다. 미리보기부터 다시 해 주세요")
        lines, report = _place(plan.seed, brief, page)
        if report != plan.report:
            raise SeedError(f"계정 {account}: 계획이 미리 본 것과 다릅니다. 미리보기부터 다시 해 주세요")
        if not report.body:
            raise SeedError(f"계정 {account}: 프로필로 옮길 줄이 없어 쓰지 않았습니다")
        profile_store.save(s, account, lines)
        profile_store.publish(s, account, lines, title="나 프로필로 옮김", reason="profile-seed")


def write_plan(path: Path, plan: Plan) -> None:
    """계획을 주인만 읽게 쓴다. 브리프와 본인 페이지의 글이 들어 있다."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        os.fchmod(fd, 0o600)  # 이미 있던 파일이면 권한이 넓을 수 있다. 글을 쓰기 전에 좁힌다
        f.truncate()
        f.write(plan.model_dump_json(indent=1))


def read_plan(path: Path) -> Plan:
    try:
        return Plan.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        raise SeedError(f"계획 파일을 읽을 수 없습니다: {path}") from None


def _read(s: Session, account: str) -> tuple[Brief | None, Page | None]:
    """지금 공용 브리프와 본인 페이지. 이미 옮겼으면 거절한다."""
    if profile_store.started(s, account):
        raise SeedError(f"계정 {account}: 이미 나 프로필이 있습니다. 고치려면 웹의 브리프 화면을 씁니다")
    page = s.scalar(
        select(Page).where(
            Page.account == account,
            Page.profile == profile_store.PROFILE,
            Page.type == "entity",
            Page.slug == "me",
            Page.status != "merged",
        )
    )
    return briefs.current(s, account, SHARED), page


def _fingerprint(brief: Brief | None, page: Page | None) -> str:
    """원본의 지문. 페이지를 가리면 판 번호는 그대로고 글만 바뀌어서 글까지 넣는다."""
    parts = [brief and [brief.version, brief.body], page and [page.version, page.current]]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def _numbered(brief: Brief | None, page: Page | None) -> tuple[dict[str, str], str]:
    """번호 → 원본 줄, 그리고 모델에 줄 글. 빈 줄만 뺀다. 제목에도 번호를 붙여, 제목으로만 쓴 규칙이 말없이 빠지지 않게 한다."""
    source: dict[str, str] = {}
    asked: list[str] = []
    texts = (("S", "사람이 쓴 공용 브리프", brief.body if brief else ""), ("M", "본인 페이지 (entity/me)", page.current if page else ""))
    for mark, title, text in texts:
        asked.append(f"=== {title} ===")
        for n, raw in enumerate(filter(str.strip, text.splitlines()), 1):
            source[f"{mark}{n}"] = raw.strip()
            asked.append(f"{mark}{n}| {raw.strip()}")
    return source, "\n".join(asked)


def _ask(app: App, account: str, asked: str) -> ProfileSeed:
    try:
        seed, usage = app.llm.seed_profile(asked)
    except OutputTruncated as e:
        with app.db.tx() as s:
            metering.record_usage(s, e.usage, account, profile_store.PROFILE)
        raise
    with app.db.tx() as s:
        metering.record_usage(s, usage, account, profile_store.PROFILE)
    return seed


def _place(seed: ProfileSeed, brief: Brief | None, page: Page | None) -> tuple[list[Line], Report]:
    """모델의 답 → 프로필 줄과, 원본 줄마다 간 곳. 출처는 모델이 아니라 원본 번호로 정한다: 공용 브리프 = 사용자의 말, 본인 페이지 = 짐작."""
    source, _ = _numbered(brief, page)
    lines: list[Line] = []
    used: set[str] = set()
    for item in seed.items:
        nums = [n for n in item.source_ids if n in source]
        if item.to == "profile":
            body = profile_lines.clean(item.body)
            if not nums or not body or len(body) > PROFILE_LINE_MAX:
                continue  # 원본에 없는 말, 너무 긴 줄. 원본 줄은 '남은 줄'로 나온다
            said = brief if any(n.startswith("S") for n in nums) else None
            at = said.approved_at if said else page.updated_at if page else None
            assert at is not None  # 번호는 있는 글에만 붙는다
            line = profile_lines.find(lines, body)
            if line is None:
                lines.append(Line(item.section or "preference", body, "user" if said else "inferred", "active", at))
            elif said:
                line.origin, line.evidence_at = "user", at
        used.update(nums)
    profile_lines.fit(lines)

    def originals(to: str) -> list[str]:
        nums = {n for item in seed.items if item.to == to for n in item.source_ids}
        return [text for num, text in source.items() if num in nums]

    return lines, Report(
        body=profile_lines.render(lines),
        rules=originals("rule"),
        dropped=originals("drop"),
        left=[text for num, text in source.items() if num not in used],
        demoted=[x.body for x in lines if x.status == "demoted"],
    )


def describe(plan: Plan, head: str) -> str:
    """터미널에 보여 줄 글."""
    r = plan.report
    out = [f"계정 {plan.account}: {head}", "", f"[나 프로필] {len(r.body):,}자 / {PROFILE_LIMIT:,}자", r.body or "(없음)"]
    for title, lines in (
        ("지침 파일(CLAUDE.md, AGENTS.md 등)로 옮길 규칙", r.rules),
        ("뺀 것", r.dropped),
        ("어디에도 가지 않은 원본 줄", r.left),
        ("자리가 넘쳐 내려간 줄", r.demoted),
    ):
        out += ["", f"[{title}] {len(lines)}줄", *(lines or ["(없음)"])]
    return "\n".join(out)
