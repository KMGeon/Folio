"""읽기 경로를 빠르게 하는 장치가 그대로 있는지 본다. 시간은 재지 않는다 (숫자는 docs/PERFORMANCE.md)."""

import dataclasses
import threading

import httpx
from sqlalchemy import text

from folio_memory_server.ai import config
from folio_memory_server.ai.runtime import build_models
from folio_memory_server.db.models import Chunk
from folio_memory_server.ingest import episodes
from folio_memory_server.providers.voyage import VoyageEmbedder, VoyageReranker
from folio_memory_server.search import candidates
from folio_memory_server.search import service as search


def ep(app, body, key):
    return episodes.add_episode(app, account="acct", profile="personal", kind="note", body=body, idempotency_key=key)[0]


def test_every_connection_carries_the_planner_settings(app):
    with app.db.tx() as s:
        assert (s.scalar(text("show jit")), s.scalar(text("show random_page_cost"))) == ("off", "1.1")


def test_word_candidates_cut_by_hits_then_by_likeness(app, monkeypatch):
    """낱말 수가 같은 조각이 자리보다 많으면 글자가 닮은 것이 남는다. 낱말을 더 많이 맞힌 조각은 닮지 않아도 앞이다."""
    monkeypatch.setattr(candidates, "FETCH", 3)
    long_tail = " 그리고 상관없는 긴 이야기가 한참 이어진다" * 5
    both = ep(app, "Alpha 다음에 beta" + long_tail, "both")
    far = [ep(app, f"alpha {i}" + long_tail, f"far{i}") for i in range(4)]
    near = [ep(app, "alpha bet", "near0"), ep(app, "ALPHA be", "near1")]
    with app.db.tx() as s:
        rows = candidates.worded(s, [Chunk.account == "acct"], ["alpha", "beta"], "alpha beta")
    assert [(r["source_id"], r["hits"]) for r in rows] == [(both, 2), (near[0], 1), (near[1], 1)]
    assert not {r["source_id"] for r in rows} & set(far)


def test_word_lookup_has_room_to_note_every_matching_row(app, monkeypatch):
    """낱말 찾기는 넉넉한 작업 메모리로 돌고, 그 설정은 같은 연결의 다음 일에 남지 않는다."""
    seen = []
    monkeypatch.setattr(candidates, "worded", lambda s, *_: seen.append(s.scalar(text("show work_mem"))) or [])
    with app.db.tx() as s:
        before = s.scalar(text("show work_mem"))
    search.search(app, account="acct", profiles=["personal"], include_shared=False, query="재고")
    with app.db.tx() as s:
        assert (seen, s.scalar(text("show work_mem"))) == (["16MB"], before)


def test_words_are_looked_up_while_the_question_is_embedded(app, monkeypatch):
    """질문의 벡터를 기다리는 동안 낱말 찾기가 끝나 있다. 차례로 하면 여기서 기다리다 실패한다."""
    target = ep(app, "주문 오류 코드 XQ-9931 은 재고 동기화 실패", "t")
    looked = threading.Event()
    real = candidates.worded

    def worded(*a):
        rows = real(*a)
        looked.set()
        return rows

    class Slow:
        model = app.embedder.model

        def embed(self, texts, input_type):
            assert looked.wait(10), "낱말 찾기가 벡터를 기다리고 있다"
            return app.embedder.embed(texts, input_type)

    monkeypatch.setattr(candidates, "worded", worded)
    slow = dataclasses.replace(app, embedder=Slow())
    found = search.search(slow, account="acct", profiles=["personal"], include_shared=False, query="XQ-9931")
    assert found["results"][0]["source_id"] == target


def test_both_models_of_one_search_share_a_connection(app):
    """찾기 한 번이 이어서 부르는 두 모델이 연결을 따로 맺지 않는다."""
    voyage = config.AiConfig(1, None, config.EmbedChoice("voyage", "a"), None, config.RerankChoice("voyage", "b"), {}, {"voyage": "k"})
    embedder, reranker, _ = build_models(app.settings, voyage)
    assert isinstance(embedder, VoyageEmbedder) and isinstance(reranker, VoyageReranker)
    assert embedder._http is reranker._http


def test_the_shared_connection_keeps_the_rerankers_own_time_limit():
    """검색은 재정렬을 오래 기다리지 않는다. 연결을 임베딩과 함께 써도 그 한도는 요청마다 따로 건다."""
    waits = {}

    def answer(request):
        waits[request.url.path] = request.extensions["timeout"]["read"]
        return httpx.Response(200, json={"data": []})

    web = httpx.Client(transport=httpx.MockTransport(answer), timeout=20.0)
    VoyageEmbedder("k", "a", web).embed(["q"], "query")
    VoyageReranker("k", "b", 1.5, web).rerank("q", ["d"], 1)
    assert waits == {"/v1/embeddings": 20.0, "/v1/rerank": 1.5}
