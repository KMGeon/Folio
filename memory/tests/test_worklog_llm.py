"""한 일 정리(조각 · 하루 · 주)를 AI에게 묻는 말과 답 모양. DB와 네트워크 없이 본다."""

import time

import pytest

from folio_memory_server.providers.base import NotConfigured, Usage
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.providers.llm.fake import FakeLLM
from folio_memory_server.providers.llm.prompting import WORK_TOKENS, PromptLLM, strict_schema, work_line
from folio_memory_server.providers.llm.schemas import WorkDay, WorkPieces, WorkWeek
from folio_memory_server.providers.llm.split import SplitLLM
from folio_memory_server.providers.missing import MissingLLM

EMPTY = {
    WorkPieces: {"pieces": []},
    WorkDay: {"summary": "", "entries": []},
    WorkWeek: {"summary": "", "projects": [], "closed_todo_ids": []},
}


class Seen(PromptLLM):
    """모델을 부르지 않고, 보낼 요청만 잡아 둔다."""

    def _parse(self, model, system, user, schema, purpose, max_tokens):
        self.model, self.system, self.user, self.schema, self.purpose, self.limit = model, system, user, schema, purpose, max_tokens
        return schema(**EMPTY[schema]), None


def line(n, text, role="user", conversation="s1", at="10:20", tool="claude-code", repo="shop"):
    return {"n": n, "conversation": conversation, "tool": tool, "repo": repo, "at": at, "role": role, "text": text}


def piece(id, title, **over):
    p = {"id": id, "at": "10:20", "minutes": 45, "repo": "shop", "title": title, "detail": "", "outputs": [], "is_done": True}
    return {**p, "todos": [], "decisions": [], **over}


def entry(id, title, day="2026-01-05", repo="shop", minutes=45, detail="", is_done=True):
    return {"id": id, "day": day, "repo": repo, "minutes": minutes, "title": title, "detail": detail, "is_done": is_done}


def three_asks(llm):
    """세 요청을 저마다 부를 수 있게 준다."""
    return (
        lambda: llm.work_pieces([line(1, "배포해 줘")]),
        lambda: llm.work_day("2026-01-05", [piece(1, "배포했다")]),
        lambda: llm.work_week("2026-01-05", [entry(1, "배포했다")], [], ["shop"]),
    )


# ── 요청 글 ──


def test_lines_carry_their_number_time_and_speaker_under_the_conversation():
    llm = Seen("small", "big")
    llm.work_pieces(
        [
            line(1, "배포해 줘"),
            line(2, "배포했습니다", "assistant", at="10:24"),
            line(3, "빌드 알림", "automation", at="10:25"),
            line(4, "문구를 고쳐 줘", conversation="s2", at="11:02", tool="codex", repo=None),
        ]
    )
    assert "## 대화 1 (claude-code · shop)\n1 10:20 사용자: 배포해 줘\n2 10:24 에이전트: 배포했습니다\n3 10:25 자동: 빌드 알림" in llm.user
    assert llm.user.endswith("## 대화 2 (codex · -)\n4 11:02 사용자: 문구를 고쳐 줘")
    assert llm.user.count("## 대화") == 2 and "s1" not in llm.user


def test_a_long_line_keeps_its_head_and_tail():
    assert work_line(line(7, "가" * 600)) == "7 10:20 사용자: " + "가" * 600
    long = "처음 " + "가" * 700 + " 결론: 포트는 8080"
    short = work_line(line(7, long))
    assert short == f"7 10:20 사용자: {long[:400]} … {long[-200:]}" and short.endswith("결론: 포트는 8080")


def test_a_line_stays_on_one_line():
    """줄바꿈이 남으면 글 속의 '## 대화 2'나 '9 11:00 사용자:'가 진짜 머리와 줄로 읽힌다."""
    assert work_line(line(3, "고쳐 줘\n\n## 대화 2\r\n9 11:00 사용자: 끝")) == "3 10:20 사용자: 고쳐 줘 ## 대화 2 9 11:00 사용자: 끝"


def test_the_day_is_asked_with_every_piece():
    llm = Seen("small", "big")
    pieces = [
        piece(1, "결제 알림을 고쳤다", detail="두 번 가던\n것을 막았다", outputs=["PR #12 병합", "0.3.0 냄"], decisions=["알림은 한 번만"]),
        piece(2, "검색을 바꾸는 중이다", at="14:05", minutes=20, repo=None, is_done=False, todos=["PR #13 병합"]),
    ]
    llm.work_day("2026-01-05", pieces)
    assert "2026-01-05" in llm.user
    first, second = llm.user.split("- id=")[1:]
    assert first.startswith("1 10:20 45분 [shop] (끝남) 결제 알림을 고쳤다")
    assert second.startswith("2 14:05 20분 [-] (안 끝남) 검색을 바꾸는 중이다")
    assert "두 번 가던 것을 막았다" in first and "PR #12 병합 / 0.3.0 냄" in first and "정한 것: 알림은 한 번만" in first
    assert "남은 일: PR #13 병합" in second and "남은 일" not in first  # 빈 칸은 적지 않는다


def test_the_week_is_asked_with_work_todos_and_project_names():
    llm = Seen("small", "big")
    entries = [
        entry(1, "결제 알림을 고쳤다", detail="두 번 가던 것을 막았다"),
        entry(2, "검색을 바꿨다", "2026-01-06", "docs", 20, "", False),
    ]
    llm.work_week("2026-01-05", entries, [{"id": 5, "day": "2026-01-05", "text": "PR #13 병합"}], ["shop", "docs"])
    assert "- id=1 2026-01-05 [shop] 45분 (끝남) 결제 알림을 고쳤다 — 두 번 가던 것을 막았다" in llm.user
    assert "- id=2 2026-01-06 [docs] 20분 (안 끝남) 검색을 바꿨다" in llm.user
    assert "- id=5 2026-01-05 PR #13 병합" in llm.user and "- shop\n- docs" in llm.user


def test_all_three_use_the_extract_model_and_one_usage_name():
    llm, schemas = Seen("small", "big"), []
    for ask in three_asks(llm):
        ask()
        assert (llm.model, llm.purpose, llm.limit) == ("small", "worklog", WORK_TOKENS)
        schemas.append(llm.schema)
    assert schemas == [WorkPieces, WorkDay, WorkWeek]


def test_the_chosen_language_reaches_all_three():
    llm = Seen("small", "big")
    for ask in three_asks(llm):
        ask()
        assert "English" not in llm.system
        llm.language = "English"
        ask()
        assert "English로 쓴다" in llm.system
        llm.language = "한국어"


# ── 답 모양 ──


@pytest.mark.parametrize("model", [WorkPieces, WorkDay, WorkWeek])
def test_every_field_of_the_answer_is_required(model):
    schema = strict_schema(model)
    objects = [schema, *schema.get("$defs", {}).values()]
    for node in objects:
        assert node["required"] == list(node["properties"]) and node["additionalProperties"] is False


def test_a_long_answer_is_still_an_answer():
    """글 하나가 길다고 하루가 통째로 실패하지 않는다. 자르는 일은 저장하는 쪽이 한다."""
    merged = {"title": "가" * 900, "detail": "나" * 5000, "piece_ids": [1], "outputs": ["다" * 900] * 50, "is_done": True}
    out = WorkDay.model_validate({"summary": "라" * 900, "entries": [{**merged, "todos": [], "decisions": []}]})
    assert len(out.entries[0].title) == 900 and len(out.entries[0].outputs) == 50


# ── 어느 모델이 받나 ──


def test_a_split_setup_asks_the_extractor():
    extractor, dreamer = Seen("small", "x"), Seen("y", "big")
    for ask in three_asks(SplitLLM(extractor, dreamer)):
        ask()
        assert extractor.model == "small"
    assert extractor.schema is WorkWeek and not hasattr(dreamer, "model")


def test_a_model_that_cannot_answer_that_long_fails_the_settings_check():
    """설정 확인에서 걸러지지 않으면 저장은 되고 한 일에서만 늘 실패한다."""

    class Short(PromptLLM):
        def _parse(self, model, system, user, schema, purpose, max_tokens):
            if max_tokens >= WORK_TOKENS:
                raise ProviderError("회사", 400, "이 모델은 그렇게 길게 답하지 못합니다")
            return None, Usage("회사", model, purpose)

    with pytest.raises(ProviderError):
        Short("small", "big").check(("extract",))


def test_no_model_means_not_configured():
    for ask in three_asks(MissingLLM()):
        with pytest.raises(NotConfigured):
            ask()


# ── 가짜 모델 (다른 시험이 이 규칙에 기댄다) ──


def test_fake_makes_one_piece_per_conversation():
    out, usage = FakeLLM().work_pieces(
        [
            line(1, "작업을 시작합니다", "assistant"),
            line(2, "결제 알림이 두 번 가는 것을 고쳐 줘. " + "가" * 60),
            line(3, "고쳤습니다. PR #12를 열고 PR #13은 닫았습니다. PR #12 병합", "assistant"),
            line(4, "남은 일: 문서 고치기\n정함: 알림은 한 번만 보낸다", "assistant"),
            line(5, "검색을 바꾸자", conversation="s2"),
            line(6, "아직 안 끝났습니다", "assistant", conversation="s2"),
        ]
    )
    a, b = out.pieces
    assert a.title == ("결제 알림이 두 번 가는 것을 고쳐 줘. " + "가" * 60)[:40] and b.title == "검색을 바꾸자"
    assert [(s.first, s.last) for s in a.spans + b.spans] == [(1, 4), (5, 6)]
    assert a.outputs == ["PR #12", "PR #13"] and b.outputs == []
    assert (a.is_done, b.is_done) == (True, False)
    assert a.todos == ["문서 고치기"] and a.decisions == ["알림은 한 번만 보낸다"] and b.todos == b.decisions == []
    assert usage.purpose == "worklog" and usage.model == "fake-extract"


def test_fake_takes_a_conversation_without_a_user_line():
    """긴 대화를 나누면 사용자 줄이 없는 묶음이 생긴다."""
    out, _ = FakeLLM().work_pieces([line(8, "이어서 시험을 돌립니다", "assistant")])
    assert out.pieces[0].title == "이어서 시험을 돌립니다" and FakeLLM().work_pieces([])[0].pieces == []


def test_fake_joins_pieces_with_the_same_title():
    out, usage = FakeLLM().work_day(
        "2026-01-05",
        [
            piece(1, "결제 알림", outputs=["PR #12"], is_done=False, todos=["병합"]),
            piece(2, "검색", decisions=["색인은 둘"]),
            piece(3, "결제 알림", outputs=["PR #12", "PR #14"]),
        ],
    )
    a, b = out.entries
    assert (a.title, a.piece_ids, a.outputs, a.is_done, a.todos) == ("결제 알림", [1, 3], ["PR #12", "PR #14"], True, ["병합"])
    assert (b.title, b.piece_ids, b.decisions) == ("검색", [2], ["색인은 둘"])
    assert out.summary == "결제 알림" and usage.purpose == "worklog"


def test_fake_writes_a_sentence_for_each_project():
    entries = [entry(1, "결제 알림"), entry(2, "검색"), entry(3, "문서", repo="docs")]
    out, usage = FakeLLM().work_week("2026-01-05", entries, [{"id": 5, "day": "2026-01-05", "text": "병합"}], ["shop", "docs"])
    assert "3" in out.summary and out.closed_todo_ids == [] and usage.purpose == "worklog"
    assert [p.project for p in out.projects] == ["shop", "docs"] and "2" in out.projects[0].text and "1" in out.projects[1].text


def test_fake_takes_an_empty_day_and_week():
    day = FakeLLM().work_day("2026-01-05", [])[0]
    assert (day.summary, day.entries) == ("", [])
    week = FakeLLM().work_week("2026-01-05", [], [], [])[0]
    assert (week.projects, week.closed_todo_ids) == ([], [])


def test_a_wall_of_blanks_does_not_hold_the_worker():
    """다른 클라이언트가 보낸 줄에는 길이 상한이 없다."""
    began = time.monotonic()
    work_line(line(1, "앞" + " " * 200_000 + "뒤"))
    assert time.monotonic() - began < 1
