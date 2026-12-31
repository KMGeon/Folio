"""테스트·e2e용 규칙 기반 LLM."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import cast

from ..base import Usage
from .schemas import (
    AnswerOutput,
    DreamOutput,
    ExtractedNote,
    Extraction,
    LineEdit,
    LineSpan,
    PageType,
    PageWrite,
    ProfileSeed,
    ProjectLine,
    QuestionsOutput,
    ReviewOutput,
    SeedItem,
    StandupItem,
    StandupOutput,
    StepLine,
    UsedRef,
    WorkDay,
    WorkMerge,
    WorkPiece,
    WorkPieces,
    WorkWeek,
)

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(s: str) -> str:
    return _SLUG_RE.sub("-", s.lower()).strip("-")[:60] or "general"


def _unique(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))


class FakeLLM:
    extract_model = "fake-extract"
    dream_model = "fake-dream"

    def extract(self, lines: list[dict], repo: str | None, today: str, context: Sequence[dict] = (), known: Sequence[str] = ()):
        notes = []
        for line in lines:
            t = line["text"].strip()
            if line["role"] not in ("user", "assistant") or len(t) < 15 or t.endswith("?") or "제안" in t:
                continue
            notes.append(ExtractedNote(body=t, line_uuids=[line["line_uuid"]]))
        return Extraction(notes=notes), Usage("fake", self.extract_model, "extract", sum(len(x["text"]) for x in lines) // 3, 50)

    def dream(
        self,
        profile: str,
        episodes: list[dict],
        pages: list[dict],
        today: str,
        briefs: dict[str, str] | None = None,
        profile_lines: list[dict] | None = None,
    ):
        """노트 본문의 [type/slug]가 가리키는 페이지에 한 줄을 더한다. 새 페이지는 본문을 쓰고, 있는 페이지는 더할 줄만 낸다.

        본문이 안 보이는 페이지는 가리키기만 한다(need_body). '일회성'이 든 노트는 kept, '아마'가 든 노트는 held다."""
        by_key = {(p["type"], p["slug"]): p for p in pages}
        writes: dict[tuple[str, str], PageWrite] = {}
        kept, held, known, need = [], [], [], []
        for e in episodes:
            body = e["body"]
            m = re.search(r"\[(work|entity|playbook|reference)/([a-z0-9-]+)\]", body)
            if "일회성" in body:
                kept.append(e["id"])
                continue
            if "아마" in body:
                held.append(e["id"])
                continue
            if m:
                key = (m.group(1), m.group(2))
            else:
                key = ("work", slugify(e.get("repo") or "general") + "-notes")
            ref = UsedRef(episode_id=e["id"], type=cast(PageType, key[0]), slug=key[1])
            text = re.sub(r"\[(work|entity|playbook|reference)/[a-z0-9-]+\]\s*", "", body).strip()
            page, w = by_key.get(key), writes.get(key)
            if page is not None and not page.get("full"):
                need.append(ref)
                continue
            written = "\n".join(
                [page["current"] if page else "", (w.current or "") if w else "", *((x.new or "") for x in (w.edits if w else []))]
            )
            if text and text in written:
                known.append(ref)
                continue
            if w is None:
                w = writes[key] = PageWrite(
                    type=ref.type,
                    slug=ref.slug,
                    title=key[1].replace("-", " "),
                    summary=text[:150],
                    repo=e.get("repo"),
                    change=f"추가: {text[:80]}",
                    episode_ids=[],
                )
            line = f"- {text} ({today} 기준)"
            if page is None:
                w.current = f"{w.current}\n{line}" if w.current else line
            else:
                w.edits.append(LineEdit(op="add", new=line))
            w.summary = text[:150]
            w.episode_ids.append(e["id"])
        out = DreamOutput(
            writes=list(writes.values()),
            already_known=known,
            need_body=need,
            kept=kept,
            held=held,
            cards=[],
            summary=f"{len(writes)} pages",
        )
        return out, Usage("fake", self.dream_model, "dream", sum(len(e["body"]) for e in episodes) // 3, 100)

    def review(self, profile: str, pages: list[dict], today: str):
        """고칠 것을 찾지 않는다 (가짜 모델은 글의 뜻을 모른다). 돌아보기의 동작은 시험이 답을 바꿔 끼워 본다."""
        out = ReviewOutput(fixes=[], merges=[], splits=[], renames=[], summary="nothing to fix")
        return out, Usage("fake", self.dream_model, "dream", sum(len(p["current"]) for p in pages) // 3, 20)

    def seed_profile(self, source: str):
        """'규칙'이 든 줄 = 지침 파일로, '일정'이 든 줄과 제목 = 뺄 것, 나머지 = 선호."""
        items = []
        for num, text in re.findall(r"^([SM]\d+)\| (.+)$", source, re.M):
            to = "rule" if "규칙" in text else "drop" if "일정" in text or text.startswith("#") else "profile"
            items.append(SeedItem(to=to, section="preference" if to == "profile" else None, body=text, source_ids=[num]))
        return ProfileSeed(items=items), Usage("fake", self.dream_model, "dream", len(source) // 3, 50)

    def standup(self, day: str, yesterday: list[dict], today: list[dict], previous: dict | None):
        """어제 노트 앞 6개 = 어제 한 일, 오늘 노트 + 지난 '오늘 할 일' = 오늘 할 일, '막힘'이 든 노트 = 막힌 일."""

        def item(e: dict) -> StandupItem:
            return StandupItem(text=e["body"][:300], tags=[t for t in (e.get("agent"), e.get("repo")) if t][:3], episode_ids=[e["id"]])

        blocked = [item(e) for e in yesterday + today if "막힘" in e["body"]]
        plain = [e for e in yesterday if "막힘" not in e["body"]]
        carried = [StandupItem(text=it["text"]) for it in (previous or {}).get("today", [])]
        todo = [item(e) for e in today if "막힘" not in e["body"]] + carried
        out = StandupOutput(yesterday=[item(e) for e in plain[:6]], today=todo[:5], blockers=blocked[:5])
        return out, Usage("fake", self.extract_model, "standup", sum(len(e["body"]) for e in yesterday + today) // 3, 50)

    def work_pieces(self, lines: list[dict]):
        """대화마다 조각 하나: 제목 = 첫 사용자 줄의 앞 40자, 때 = 사용자 줄마다 하나, 나온 것 = 글에 나온 'PR #숫자'.

        '안 끝'이 든 대화는 안 끝난 일이고, '남은 일: X' 줄은 남은 일, '정함: X' 줄은 정한 것이다."""
        talks: dict[str, list[dict]] = {}
        for ln in lines:
            talks.setdefault(ln["conversation"], []).append(ln)

        def short(ln: dict) -> str:
            return " ".join(ln["text"].split())[:40]

        pieces = []
        for talk in talks.values():
            text = "\n".join(ln["text"] for ln in talk)
            asked = [ln for ln in talk if ln["role"] == "user"]
            pieces.append(
                WorkPiece(
                    title=short((asked or talk)[0]),
                    detail=" ".join(talk[-1]["text"].split())[:200],
                    spans=[LineSpan(first=talk[0]["n"], last=talk[-1]["n"])],
                    outputs=_unique(re.findall(r"PR #\d+", text)),
                    is_done="안 끝" not in text,
                    steps=[StepLine(line=ln["n"], text=short(ln)) for ln in asked],
                    todos=re.findall(r"^남은 일: *(.+)$", text, re.M),
                    decisions=re.findall(r"^정함: *(.+)$", text, re.M),
                )
            )
        return WorkPieces(pieces=pieces), self._work_usage(ln["text"] for ln in lines)

    def work_day(self, day: str, pieces: list[dict]):
        """제목이 같은 조각은 하나로 합친다. 설명과 끝났는지는 마지막 조각의 것이고, 요약은 첫 한 일의 제목이다."""
        same: dict[str, list[dict]] = {}
        for p in pieces:
            same.setdefault(p["title"], []).append(p)
        entries = [
            WorkMerge(
                title=title,
                detail=group[-1]["detail"],
                piece_ids=[p["id"] for p in group],
                outputs=_unique(x for p in group for x in p["outputs"]),
                is_done=group[-1]["is_done"],
                todos=_unique(x for p in group for x in p["todos"]),
                decisions=_unique(x for p in group for x in p["decisions"]),
            )
            for title, group in same.items()
        ]
        return WorkDay(summary=entries[0].title if entries else "", entries=entries), self._work_usage(p["title"] for p in pieces)

    def work_week(self, week: str, entries: list[dict], todos: list[dict], projects: list[str]):
        """한 일의 수만 센다. 끝난 남은 일은 찾지 않는다 (가짜 모델은 글의 뜻을 모른다)."""
        lines = [ProjectLine(project=name, text=f"{name}에서 {sum(e['repo'] == name for e in entries)}개를 했다") for name in projects]
        out = WorkWeek(summary=f"한 일 {len(entries)}개를 했다", projects=lines, closed_todo_ids=[])
        return out, self._work_usage(e["title"] for e in entries)

    def _work_usage(self, texts: Iterable[str]) -> Usage:
        return Usage("fake", self.extract_model, "worklog", sum(map(len, texts)) // 3, 50)

    def answer(self, question: str, today: str, memories: list[dict]):
        """물음의 낱말(두 글자 이상)이 든 첫 기억의 첫 줄이 답이다. 그런 기억이 없으면 모른다."""
        words = [w for w in re.findall(r"\w+", question.lower()) if len(w) >= 2]
        out = AnswerOutput(found=False, answer="", detail="", sources=[], near=[n for n, m in enumerate(memories, 1) if m["title"]][:2])
        for n, m in enumerate(memories, 1):
            if any(w in m["text"].lower() for w in words):
                first, *rest = m["text"].splitlines()
                out = AnswerOutput(found=True, answer=first, detail=" ".join(rest)[:300], sources=[n], near=[])
                break
        return out, Usage("fake", self.extract_model, "answer", sum(len(m["text"]) for m in memories) // 3, 50)

    def suggest(self, topics: list[dict]):
        out = QuestionsOutput(questions=[f"{t['title']}은 지금 어떤가?" for t in topics[:4]])
        return out, Usage("fake", self.extract_model, "answer", sum(len(t["summary"]) for t in topics) // 3, 50)
