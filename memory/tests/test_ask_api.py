"""기억에 물어보기: 답과 근거(가짜 모델 또는 시험이 바꿔 끼운 답), 추천 질문."""

from __future__ import annotations

import dataclasses

import pytest
from sqlalchemy import func, select

from folio_memory_server.ai import status as ai_status
from folio_memory_server.ask import service, suggestions
from folio_memory_server.db.models import Page, Recall, UsageRow
from folio_memory_server.ingest import chunks, episodes
from folio_memory_server.privacy import service as privacy
from folio_memory_server.providers.base import OutputTruncated, Usage
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.providers.llm.schemas import AnswerOutput, QuestionsOutput
from folio_memory_server.providers.missing import MissingLLM
from folio_memory_server.shared import state

ASK = "/api/memory/ask"
SUGGEST = "/api/memory/ask/suggestions"


@pytest.fixture(autouse=True)
def _forget_suggestions():
    suggestions.KEPT.clear()


def _note(app, body, profile="personal", account="acct"):
    return episodes.add_episode(app, account=account, profile=profile, kind="note", body=body, idempotency_key=f"{account}:{body}")[0]


def _page(app, slug, title, summary, profile: str | None = "personal", current="본문"):
    row = {"type": "work", "slug": slug, "title": title, "summary": summary, "current": current}
    with app.db.tx() as s:
        p = Page(account="acct", profile=profile, **row)
        s.add(p)
        s.flush()
        texts = chunks.page_chunk_texts(row)
        vectors = app.embedder.embed(texts, "document")[0]
        chunks.insert_chunks(
            s, account="acct", profile=profile, source_type="page", source_id=p.id, texts=texts, vectors=vectors, model=app.embedder.model
        )
        return p.id


def _company(app, provider):
    """설정 화면이 보여 줄 그 회사의 상태."""
    with app.db.tx() as s:
        return ai_status.load(s)[provider].state


def _with_llm(client, app, monkeypatch, **methods):
    """이 요청들만 다른 모델이 답하게 한다. 받은 인자는 돌려준 목록에 쌓인다."""
    seen: list[tuple] = []

    def wrap(result):
        def call(*args):
            seen.append(args)
            if isinstance(result, Exception):
                raise result
            return result, Usage("fake", "fake-extract", "answer", 10, 5)

        return call

    llm = type(
        "Llm", (), {"extract_model": "fake-extract", "dream_model": "fake-dream", **{k: staticmethod(wrap(v)) for k, v in methods.items()}}
    )()
    monkeypatch.setitem(state.STATE, "app", dataclasses.replace(app, llm=llm))
    return seen


@pytest.mark.parametrize(
    ("said", "shown"),
    [
        ("기억 2에 따르면 먼저 묻는다.", "'배포 규칙'에 따르면 먼저 묻는다."),
        ("기억 1번과 기억 2가 같다.", "노트과 '배포 규칙'가 같다."),
        ("기억 2개가 같은 말을 한다. 기억 12개도 그렇다.", "기억 2개가 같은 말을 한다. 기억 12개도 그렇다."),
        ("기억 2월 노트와 기억 9, 기억 2026-12-31.", "기억 2월 노트와 기억 9, 기억 2026-12-31."),
    ],
)
def test_numbers_only_the_model_saw_become_titles(said, shown):
    assert service._named([{"title": None}, {"title": "배포 규칙"}], said) == shown


def test_answers_with_the_memory_it_came_from(client, app, make_key):
    n = _note(app, "맥미니는 루나 모델을 쓴다")
    r = client.post(ASK, json={"question": "맥미니는 어떤 모델을 쓰지?"}, headers=make_key()).json()
    assert r["found"] is True and r["answer"] == "맥미니는 루나 모델을 쓴다"
    assert [(s["id"], s["profile"]) for s in r["sources"]] == [(f"episode:{n}", "personal")]
    assert r["near"] == [] and r["profile"] == "personal"


def test_drops_sources_the_search_did_not_find(client, app, make_key, monkeypatch):
    a, b = _note(app, "배포는 태그를 달면 시작된다"), _note(app, "배포 전에는 백업을 한다")
    out = AnswerOutput(found=True, answer="태그를 달면 시작된다.", detail="백업이 먼저다.", sources=[99, 1, 0, 1, 2, -1], near=[1, 1, 9])
    _with_llm(client, app, monkeypatch, answer=out)
    r = client.post(ASK, json={"question": "배포는 언제 시작돼?"}, headers=make_key()).json()
    assert r["found"] is True
    assert sorted(s["source_id"] for s in r["sources"]) == sorted([a, b])  # 없는 번호는 빠지고 같은 번호는 한 번만


@pytest.mark.parametrize(
    "out",
    [
        AnswerOutput(found=True, answer="빨간색이다.", detail="", sources=[], near=[1, 1, 9]),  # 근거를 대지 못했다
        AnswerOutput(found=True, answer="빨간색이다.", detail="", sources=[7], near=[1, 1, 9]),  # 없는 근거만 댔다
        AnswerOutput(found=True, answer=" ", detail="", sources=[1], near=[1, 1, 9]),  # 답이 비었다
        AnswerOutput(found=False, answer="빨간색일 것이다.", detail="짐작이다.", sources=[1], near=[1, 9]),  # 모른다면서 답을 적었다
    ],
)
def test_an_answer_without_real_sources_becomes_not_found(client, app, make_key, monkeypatch, out):
    _page(app, "car", "자동차 정비 기록", "엔진 오일을 언제 갈았는지")
    _with_llm(client, app, monkeypatch, answer=out)
    r = client.post(ASK, json={"question": "자동차 색이 뭐지?"}, headers=make_key()).json()
    assert (r["found"], r["answer"], r["detail"], r["sources"]) == (False, "", "", [])
    assert [(p["page"], p["title"]) for p in r["near"]] == [("work/car", "자동차 정비 기록")]


def test_empty_memory_says_not_found_without_calling_the_model(client, app, make_key, monkeypatch):
    seen = _with_llm(client, app, monkeypatch, answer=AnswerOutput(found=True, answer="있다", detail="", sources=[1], near=[1, 1, 9]))
    r = client.post(ASK, json={"question": "아무거나"}, headers=make_key()).json()
    assert r["found"] is False and r["near"] == [] and seen == []


def test_other_profiles_and_accounts_never_reach_the_model(client, app, make_key, monkeypatch):
    _note(app, "비밀 약속 장소는 강남이다", profile="work")
    _note(app, "비밀 약속 장소는 부산이다", account="other")
    _page(app, "place", "비밀 약속 장소 모음", "공용 페이지의 장소는 대전", profile=None)
    _note(app, "비밀 약속 장소는 서울이다")
    seen = _with_llm(client, app, monkeypatch, answer=AnswerOutput(found=False, answer="", detail="", sources=[], near=[1, 9]))
    r = client.post(ASK, json={"question": "비밀 약속 장소가 어디지?"}, headers=make_key()).json()
    given = str(seen)
    assert "서울" in given and not any(w in given for w in ("강남", "부산", "대전"))
    assert r["near"] == []

    seen.clear()
    client.post(ASK, json={"question": "비밀 약속 장소가 어디지?"}, headers=make_key(name="s", reads_shared=True))
    assert "대전" in str(seen)  # 공용을 읽는 키에는 공용 페이지도 준다

    locked = make_key(name="w", profile="work")
    seen.clear()
    r = client.post(ASK, json={"question": "비밀 약속 장소가 어디지?", "profile": "personal"}, headers=locked).json()
    assert r["profile"] == "work"  # 잠긴 키는 다른 칸을 달라고 해도 자기 칸만 (찾기·페이지와 같다)
    assert "강남" in str(seen) and "서울" not in str(seen)


def test_leaves_a_recall_and_usage_but_not_the_question(client, app, make_key):
    _note(app, "맥미니는 루나 모델을 쓴다")
    client.post(ASK, json={"question": "맥미니 모델 password=hunter2abc"}, headers=make_key(agent="macbook"))  # allow-secret
    with app.db.tx() as s:
        rows = s.execute(select(Recall.agent, Recall.auto, Recall.hits)).all()
        used = s.scalar(select(func.count()).where(UsageRow.purpose == "answer", UsageRow.profile == "personal"))
    assert rows == [("macbook", False, 1)] and used == 1


def test_secrets_in_the_question_do_not_reach_the_model(client, app, make_key, monkeypatch):
    _note(app, "맥미니는 루나 모델을 쓴다")
    seen = _with_llm(client, app, monkeypatch, answer=AnswerOutput(found=False, answer="", detail="", sources=[], near=[1, 9]))
    client.post(ASK, json={"question": "맥미니 password=hunter2abc"}, headers=make_key())  # allow-secret
    assert seen and "hunter2abc" not in str(seen)


def test_says_what_to_do_when_there_is_no_ai_or_it_fails(client, app, make_key, monkeypatch):
    _note(app, "맥미니는 루나 모델을 쓴다")
    h, body = make_key(), {"question": "맥미니 모델"}
    monkeypatch.setitem(state.STATE, "app", dataclasses.replace(app, llm=MissingLLM()))
    r = client.post(ASK, json=body, headers=h)
    assert r.status_code == 503 and "설정" in r.json()["detail"]
    _with_llm(client, app, monkeypatch, answer=ProviderError("OpenAI", 402, "잔액이 없습니다"))
    assert client.post(ASK, json=body, headers=h).status_code == 502
    assert _company(app, "openai") == "no_credit"
    _with_llm(client, app, monkeypatch, answer=OutputTruncated("answer", Usage("fake", "fake-extract", "answer", 10, 4000)))
    assert client.post(ASK, json=body, headers=h).status_code == 502
    with app.db.tx() as s:  # 잘린 답에도 돈은 나갔다
        assert s.scalar(select(func.sum(UsageRow.output_tokens)).where(UsageRow.purpose == "answer")) == 4000


def test_ask_rules(client, make_key):
    assert client.post(ASK, json={"question": "가"}).status_code == 401
    h = make_key()
    for bad in ("", "   ", "가" * 501):
        assert client.post(ASK, json={"question": bad}, headers=h).status_code == 422, bad


def _questions(n):
    return QuestionsOutput(questions=[f"질문 {n}-{i}?" for i in range(6)])


def test_suggestions_are_kept_until_the_pages_change(client, app, make_key, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(suggestions, "clock", lambda: clock[0])
    h = make_key()
    seen = _with_llm(client, app, monkeypatch, suggest=_questions(1))
    assert client.get(SUGGEST, headers=h).json() == {"profile": "personal", "questions": []} and seen == []  # 주제가 없다

    _page(app, "deploy", "배포 방법", "태그를 달면 시작된다")
    first = client.get(SUGGEST, headers=h).json()["questions"]
    assert first == [f"질문 1-{i}?" for i in range(4)] and len(seen) == 1
    clock[0] += suggestions.KEEP_SECONDS * 3
    assert client.get(SUGGEST, headers=h).json()["questions"] == first and len(seen) == 1  # 주제가 그대로면 오래 지나도 그대로

    seen = _with_llm(client, app, monkeypatch, suggest=_questions(2))
    _page(app, "backup", "백업 방법", "밤마다 돈다")
    changed = client.get(SUGGEST, headers=h).json()["questions"]
    assert changed[0] == "질문 2-0?" and len(seen) == 1
    _page(app, "alert", "알림", "실패하면 온다")
    assert client.get(SUGGEST, headers=h).json()["questions"] == changed and len(seen) == 1  # 바뀌었어도 여섯 시간에 한 번까지
    clock[0] += suggestions.KEEP_SECONDS + 1
    client.get(SUGGEST, headers=h)
    assert len(seen) == 2


def test_suggestions_come_only_from_what_the_caller_may_read(client, app, make_key, monkeypatch):
    _page(app, "mine", "개인 주제", "요약")
    _page(app, "work", "회사 주제", "요약", profile="work")
    _page(app, "shared", "공용 주제", "요약", profile=None)
    seen = _with_llm(client, app, monkeypatch, suggest=_questions(1))
    client.get(SUGGEST, headers=make_key())
    assert "개인 주제" in str(seen) and "회사 주제" not in str(seen) and "공용 주제" not in str(seen)
    seen.clear()
    client.get(f"{SUGGEST}?profile=work", headers=make_key(name="w", profile="work"))
    assert "회사 주제" in str(seen) and "개인 주제" not in str(seen)


def test_suggestions_go_away_when_the_ai_fails_and_it_is_not_asked_again_at_once(client, app, make_key, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(suggestions, "clock", lambda: clock[0])
    _page(app, "deploy", "배포 방법", "태그를 달면 시작된다")
    h = make_key()
    seen = _with_llm(client, app, monkeypatch, suggest=ProviderError("OpenAI", 500, "고장"))
    for _ in range(2):
        r = client.get(SUGGEST, headers=h)
        assert r.status_code == 200 and r.json()["questions"] == []
    assert len(seen) == 1 and _company(app, "openai") == "unreachable"
    clock[0] += suggestions.RETRY_SECONDS + 1
    _with_llm(client, app, monkeypatch, suggest=_questions(1))
    assert len(client.get(SUGGEST, headers=h).json()["questions"]) == 4

    suggestions.KEPT.clear()
    monkeypatch.setitem(state.STATE, "app", dataclasses.replace(app, llm=MissingLLM()))
    assert client.get(SUGGEST, headers=h).json()["questions"] == []


def test_suggestions_do_not_outlive_a_redaction(client, app, make_key, monkeypatch):
    """가린 문구가 든 질문이 여섯 시간 동안 화면에 남으면 안 된다."""
    n = _note(app, "암호는 바나나다")
    _page(app, "deploy", "배포 방법", "태그를 달면 시작된다")
    h = make_key()
    _with_llm(client, app, monkeypatch, suggest=QuestionsOutput(questions=["바나나는 무엇이지?"]))
    assert client.get(SUGGEST, headers=h).json()["questions"] == ["바나나는 무엇이지?"]
    privacy.redact_episode(app, "acct", n, ["바나나"], "시험")
    _with_llm(client, app, monkeypatch, suggest=_questions(1))
    assert "바나나" not in str(client.get(SUGGEST, headers=h).json())
