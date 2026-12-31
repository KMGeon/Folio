"""웹에서 AI 회사·모델·키를 고르는 흐름. 회사는 가짜 셋: one·two는 임베딩, 둘 다 정리도 한다."""

import dataclasses

import pytest
from pydantic import SecretStr

from folio_memory_server import container
from folio_memory_server.ai import config as ai_config
from folio_memory_server.ai import crypto, reindex, service
from folio_memory_server.ai.runtime import Runtime
from folio_memory_server.ingest import episodes
from folio_memory_server.pages import dream
from folio_memory_server.providers.base import NotConfigured, Usage
from folio_memory_server.providers.fake import FakeEmbedder, NoopReranker
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.providers.llm.fake import FakeLLM
from folio_memory_server.providers.registry import PROVIDERS, Preset, Provider, embed_label
from folio_memory_server.providers.voyage import VoyageReranker
from folio_memory_server.search import service as search
from folio_memory_server.worker import runner

SECRET = "s" * 40
GOOD = "good-key-" + "1234"


class Calls:
    embedded: list[tuple[str, int]] = []
    checked: list[str] = []
    refusing: dict[str, ProviderError] = {}  # 회사 → 짧은 요청에 돌려줄 거절


def _provider(pid, embeds=True):
    class Embedder(FakeEmbedder):
        def __init__(self, key, model, web=None):
            self.model = embed_label(pid, model)

        def embed(self, texts, input_type):
            Calls.embedded.append((self.model, len(texts)))
            vecs, _ = super().embed(texts, input_type)
            shift = sum(map(ord, self.model)) % 997  # 모델마다 뜻이 다른 벡터
            return [v[shift:] + v[:shift] for v in vecs], Usage(pid, self.model, "embed" if input_type == "document" else "recall_embed")

    class LLM(FakeLLM):
        def __init__(self, key, extract_model, dream_model):
            self.extract_model, self.dream_model = extract_model, dream_model

        def check(self, uses=("extract", "dream")):
            Calls.checked.append(f"{pid}:{'+'.join(uses)}")
            if self.dream_model == "nope":
                raise ProviderError(pid, 404, "model not found")
            return [Usage(pid, self.dream_model, "check")]

    def models(key, client):
        if key != GOOD:
            raise ProviderError(pid, 401, "bad key")
        return {"llm": ["m1"], "embed": ["e1"] if embeds else []}

    def ping(key):
        if pid in Calls.refusing:
            raise Calls.refusing[pid]
        return Usage(pid, "tiny", "check", 1)

    preset = Preset("small", "big", pid if embeds else "voyage", "e1") if pid != "voyage" else None
    return Provider(pid, f"{pid}_api_key", models, ping, LLM, Embedder if embeds else None, preset=preset)  # pyright: ignore[reportArgumentType]


@pytest.fixture
def real(app, monkeypatch):
    """가짜 모델 설정이 꺼진 설치: AI가 아무것도 없는 상태로 시작한다."""
    Calls.embedded, Calls.checked, Calls.refusing = [], [], {}
    for pid in ("openai", "gemini", "voyage"):
        monkeypatch.setitem(PROVIDERS, pid, _provider(pid))
    monkeypatch.setitem(PROVIDERS, "anthropic", _provider("anthropic", embeds=False))
    s = app.settings.model_copy(update={"fake_models": False, "secret_key": SecretStr(SECRET)})
    a = container.build(s)
    yield Runtime(a, recheck=0)
    a.close()


@pytest.fixture
def api(real, client):
    from folio_memory_server.shared import state

    state.STATE["runtime"] = real
    yield client
    state.STATE.pop("runtime", None)


def _save(client, h, part, **body):
    return client.put(f"/api/memory/ai/{part}", json=body, headers=h)


def _note(app, i, text="hetzner 서버에 도커로 배포한다"):
    return episodes.add_episode(
        app, account="acct", profile="personal", kind="event", body=f"[work/p{i}] {text} {i}", idempotency_key=f"n{i}"
    )


def _find(app, q="hetzner 도커 배포", **kw):
    return search.search(app, account="acct", profiles=["personal"], include_shared=True, query=q, include_evidence=True, **kw)["results"]


def _labels(app):
    with app.db.raw_tx() as c:
        rows = c.execute("select embed_model, embed_model_next, count(*) as n from memory_chunks group by 1, 2 order by 1, 2").fetchall()
    return [(r["embed_model"], r["embed_model_next"], r["n"]) for r in rows]


def test_a_fresh_install_waits_instead_of_making_things_up(api, real, admin_h, make_key):
    assert api.get("/health").json() | {"chunks": 0} == {"ok": True, "chunks": 0, "fake_models": False, "llm": False, "embed": False}
    h = make_key()
    line = {"uuid": "u1", "role": "user", "text": "[work/demo] 배포는 도커 컴포즈로 하기로 했다"}
    assert api.post("/api/sessions/s1/lines", json={"lines": [line]}, headers=h).status_code == 200
    r = api.post("/api/memory/episodes", json={"body": "기억", "kind": "event", "idempotency_key": "k"}, headers=h)
    assert r.status_code == 503 and "검색용 AI" in r.json()["detail"]
    assert api.post("/api/memory/recall", json={"query": "배포"}, headers=h).json()["results"] == []
    runner.schedule(real.current())
    assert runner.drain(real.current()) == []  # 실패시키지 않고 기다린다

    for pid in ("openai", "anthropic"):
        assert _save(api, admin_h, f"keys/{pid}", key=GOOD).status_code == 200
    assert _save(api, admin_h, "embed", provider="openai", model="e1").status_code == 200
    assert _save(api, admin_h, "llm", provider="anthropic", extract_model="m1", dream_model="m2").status_code == 200
    runner.schedule(real.current())
    kinds = [r["kind"] for r in runner.drain(real.current())]
    assert kinds[:2] == ["extract", "dream"]
    assert api.post("/api/memory/recall", json={"query": "도커 배포"}, headers=h).json()["results"][0]["page"] == "work/demo"


def test_keys_are_sealed_and_never_come_back(api, admin_h, real):
    r = _save(api, admin_h, "keys/openai", key=GOOD)
    key = next(p for p in r.json()["providers"] if p["id"] == "openai")["key"]
    assert key == {"source": "saved", "hint": GOOD[-4:], "broken": False} and GOOD not in r.text
    with real.current().db.raw_tx() as c:
        sealed = c.execute("select sealed from memory_ai_keys").fetchone()["sealed"]
    assert GOOD not in sealed and crypto.open_(SECRET, "openai", sealed) == GOOD
    for secret, provider in [("x" * 40, "openai"), (SECRET, "gemini")]:  # 다른 열쇠, 다른 회사 줄로 바꿔치기
        with pytest.raises(crypto.CannotOpen):
            crypto.open_(secret, provider, sealed)
    with real.current().db.tx() as s:
        cfg = ai_config.load(s, real.current().settings)
        assert GOOD not in repr(cfg)
        changed = ai_config.load(
            s, real.current().settings.model_copy(update={"secret_key": SecretStr("y" * 40), "openai_api_key": SecretStr("env-key")})
        )
    assert changed.info["openai"].broken and "openai" not in changed.keys  # 환경 변수 키로 몰래 넘어가지 않는다


def test_refusals_say_what_to_do(api, admin_h, make_key, real):
    assert api.get("/api/memory/ai", headers=make_key()).status_code == 403
    bad = _save(api, admin_h, "keys/openai", key="wrong-key-99")
    assert bad.status_code == 422 and "wrong-key-99" not in bad.text
    short = _save(api, admin_h, "keys/openai", key="tiny-k")
    assert short.status_code == 422 and "tiny-k" not in short.text
    assert _save(api, admin_h, "keys/nobody", key=GOOD).status_code == 422
    assert _save(api, admin_h, "embed", provider="openai", model="e1").json()["detail"] == "openai API 키를 먼저 넣어 주세요"
    for pid in ("openai", "anthropic"):
        _save(api, admin_h, f"keys/{pid}", key=GOOD)
    assert "검색용 모델이 없습니다" in _save(api, admin_h, "embed", provider="anthropic", model="e1").json()["detail"]
    assert _save(api, admin_h, "llm", provider="openai", extract_model="m1", dream_model="nope").status_code == 422
    assert _save(api, admin_h, "llm", provider="openai", extract_model="../x", dream_model="m").status_code == 422
    assert api.get("/api/memory/ai", headers=admin_h).json()["llm"] is None  # 확인에 실패한 것은 저장되지 않는다
    _save(api, admin_h, "llm", provider="openai", extract_model="m1", dream_model="m1")
    assert api.delete("/api/memory/ai/keys/openai", headers=admin_h).status_code == 409
    assert api.delete("/api/memory/ai/keys/anthropic", headers=admin_h).status_code == 200


def test_notes_and_pages_can_come_from_different_companies(api, real, admin_h):
    for pid in ("openai", "anthropic"):
        _save(api, admin_h, f"keys/{pid}", key=GOOD)
    r = _save(api, admin_h, "llm", provider="openai", extract_model="small", dream_provider="anthropic", dream_model="big")
    assert r.json()["llm"] == {"provider": "openai", "extract_model": "small", "dream_provider": "anthropic", "dream_model": "big"}
    assert Calls.checked == ["openai:extract", "anthropic:dream"]  # 맡은 일만 확인한다
    llm = real.current().llm
    assert (llm.extract_model, llm.dream_model) == ("small", "big")
    line = {"line_uuid": "u", "role": "user", "text": "[work/demo] 도커로 배포"}
    assert llm.extract([line], None, "2026-01-01")[1].model == "small"
    assert llm.dream("personal", [], [], "2026-01-01")[1].model == "big"
    assert llm.standup("2026-01-01", [], [], None)[1].model == "small"
    for pid in ("openai", "anthropic"):  # 어느 한쪽만 쓰는 키도 지울 수 없다
        assert api.delete(f"/api/memory/ai/keys/{pid}", headers=admin_h).status_code == 409


def test_one_company_and_its_key_turn_everything_on(api, real, admin_h):
    r = _save(api, admin_h, "setup", provider="openai", key=GOOD)
    assert r.status_code == 200 and GOOD not in r.text
    assert r.json()["llm"] == {"provider": "openai", "extract_model": "small", "dream_provider": "openai", "dream_model": "big"}
    assert r.json()["embed"] == {"provider": "openai", "model": "e1"} and r.json()["switching"] is None
    assert real.current().can_think and real.current().can_embed


def test_a_company_without_search_needs_the_second_key_and_nothing_is_half_saved(api, real, admin_h):
    def state():
        v = service.view(real.current())
        return v["llm"], v["embed"], [p["id"] for p in v["providers"] if p["key"]]

    r = _save(api, admin_h, "setup", provider="anthropic", key=GOOD)
    assert r.status_code == 409 and "voyage API 키가 하나 더 필요" in r.json()["detail"]
    r = _save(api, admin_h, "setup", provider="anthropic", key=GOOD, voyage_key="wrong-key-99")
    assert r.status_code == 422 and "wrong-key-99" not in r.text
    assert _save(api, admin_h, "setup", provider="voyage", key=GOOD).status_code == 409
    assert _save(api, admin_h, "setup", provider="openai").json()["detail"] == "openai API 키를 넣어 주세요"
    assert state() == (None, None, [])
    r = _save(api, admin_h, "setup", provider="anthropic", key=GOOD, voyage_key=GOOD)
    assert r.status_code == 200 and state()[1:] == ({"provider": "voyage", "model": "e1"}, ["anthropic", "voyage"])


def test_a_model_that_does_not_answer_saves_no_key(api, real, admin_h, monkeypatch):
    broken = dataclasses.replace(PROVIDERS["openai"], preset=Preset("small", "nope", "openai", "e1"))
    monkeypatch.setitem(PROVIDERS, "openai", broken)
    assert _save(api, admin_h, "setup", provider="openai", key=GOOD).status_code == 422
    v = service.view(real.current())
    assert v["llm"] is None and v["embed"] is None and not any(p["key"] for p in v["providers"])


def test_setup_again_keeps_the_search_index_and_the_models_picked_by_hand(indexed):
    a = indexed.current()
    service.setup(a, "gemini", {}, "acct")  # 이미 있는 키로 회사만 바꾼다
    v = service.view(a)
    assert v["llm"]["provider"] == v["llm"]["dream_provider"] == "gemini"
    assert v["embed"] == {"provider": "openai", "model": "e1"} and v["switching"] is None  # 색인은 그대로
    service.save_llm(a, ai_config.LlmChoice("gemini", "mine", "gemini", "mine2"), "acct")
    service.setup(a, "gemini", {"voyage": GOOD}, "acct")
    v = service.view(a)
    assert (v["llm"]["extract_model"], v["llm"]["dream_model"]) == ("mine", "mine2") and v["embed"]["provider"] == "openai"
    assert next(p for p in v["providers"] if p["id"] == "voyage")["key"]
    assert runner.schedule(indexed.current())["switch_index"] == 0


def test_every_company_that_tidies_has_a_whole_preset():
    for pid, p in PROVIDERS.items():
        assert (p.llm is None) == (p.preset is None), pid
        if p.preset:
            assert PROVIDERS[p.preset.embed_provider].embedder, pid


def test_settings_saved_before_the_split_use_one_company(api, real, admin_h):
    _save(api, admin_h, "keys/openai", key=GOOD)
    r = _save(api, admin_h, "llm", provider="openai", extract_model="m1", dream_model="m2")  # 회사를 하나만 보내는 예전 요청
    assert r.json()["llm"]["dream_provider"] == "openai" and Calls.checked == ["openai:extract+dream"]
    with real.current().db.raw_tx() as c:
        c.execute("update memory_ai_settings set dream_provider = null, version = version + 1")  # 옮기기 전의 줄
    assert service.view(real.current())["llm"]["dream_provider"] == "openai"
    assert real.current().llm.dream_model == "m2"


def test_reranking_follows_the_key_of_a_company_that_can_do_it(app, real, monkeypatch):
    monkeypatch.setitem(PROVIDERS, "voyage", dataclasses.replace(_provider("voyage"), reranker=VoyageReranker))
    service.save_key(real.current(), "openai", GOOD, "acct")
    before = service.view(real.current())
    assert [p["id"] for p in before["providers"] if p["rerank"]] == ["voyage"]
    assert before["rerank"] is None and isinstance(real.current().reranker, NoopReranker)

    service.save_key(real.current(), "voyage", GOOD, "acct")
    now = real.current()
    assert service.view(now)["rerank"] == {"provider": "voyage", "model": now.settings.rerank_model}
    assert isinstance(now.reranker, VoyageReranker) and now.reranker.model == now.settings.rerank_model

    service.delete_key(now, "voyage")
    assert service.view(real.current())["rerank"] is None


def test_without_a_secret_keys_cannot_be_saved(app):
    with pytest.raises(service.Refused, match="MEMORY_SECRET_KEY"):
        service.save_key(app, "openai", GOOD, "acct")


def test_environment_keys_work_as_before(app, real):
    s = real.current().settings.model_copy(update={"voyage_api_key": SecretStr("v"), "anthropic_api_key": SecretStr("a")})
    a = container.build(s)
    try:
        assert a.embedder.model == "voyage-4-lite" and a.llm.dream_model == "claude-sonnet-5-5"
        v = service.view(a)
        assert v["embed"] == {"provider": "voyage", "model": "voyage-4-lite"} and v["llm"]["provider"] == "anthropic"
    finally:
        a.close()


@pytest.fixture
def indexed(real):
    """one 모델로 색인된 기억 5개."""
    for pid in ("openai", "gemini"):
        service.save_key(real.current(), pid, GOOD, "acct")
    service.save_embed(real.current(), "openai", "e1", "acct")
    a = real.current()
    for i in range(5):
        _note(a, i)
    return real


def test_switching_the_search_model_never_stops_search(indexed, monkeypatch):
    monkeypatch.setattr(reindex, "BATCH", 2)
    a = indexed.current()
    before = [r["id"] for r in _find(a, rerank=False)]
    service.save_embed(a, "gemini", "e1", "acct")
    a = indexed.current()
    assert a.embedder.model == "openai/e1" and [r["id"] for r in _find(a, rerank=False)] == before
    assert service.view(a)["switching"] | {"error": None} == {"provider": "gemini", "model": "e1", "done": 0, "total": 5, "error": None}

    # 채우는 도중에 새 기억이 옛 모델로 들어온다
    real_swap, late = reindex._swap, []

    def swap(app, target):
        if not late:
            late.append(_note(a, 9))
        return real_swap(app, target)

    monkeypatch.setattr(reindex, "_swap", swap)
    out = runner.drain(a)
    assert [r["result"] for r in out if r["kind"] == "switch_index"] == [{"embedded": 6, "model": "gemini/e1"}]
    a = indexed.current()
    assert a.embedder.model == "gemini/e1" and _labels(a) == [("gemini/e1", None, 6)]
    assert len(_find(a)) == 5 and service.view(a)["switching"] is None


def test_a_note_written_with_the_old_model_after_the_switch_is_healed(indexed):
    old = indexed.current()
    service.save_embed(old, "gemini", "e1", "acct")
    runner.drain(old)
    _note(old, 7, "늦게 온 기억 zebra")  # 바꾸기 전에 시작한 요청
    a = indexed.current()
    assert ("openai/e1", None, 1) in _labels(a)
    assert _find(a, "zebra")  # 그사이에도 낱말로는 찾힌다
    assert runner.schedule(a)["switch_index"] == 1
    runner.drain(a)
    assert _labels(a) == [("gemini/e1", None, 6)] and runner.schedule(a)["switch_index"] == 0


def test_a_failed_switch_keeps_the_old_index_and_a_new_choice_wins(indexed, monkeypatch):
    a = indexed.current()
    service.save_embed(a, "gemini", "e1", "acct")
    broken = dataclasses.replace(PROVIDERS["gemini"], embedder=lambda k, m, web: _Broken())
    monkeypatch.setitem(PROVIDERS, "gemini", broken)
    assert "error" in runner.drain(a)[0]
    v = service.view(a)
    assert v["embed"]["provider"] == "openai" and "크레딧" in v["switching"]["error"] and len(_find(a)) == 5
    service.save_embed(a, "openai", "e1", "acct")  # 되돌리기
    assert service.view(a)["switching"] is None
    runner.drain(a)
    assert _labels(a) == [("openai/e1", None, 5)]


class _Broken:
    model = "gemini/e1"

    def embed(self, texts, input_type):
        raise ProviderError("gemini", 402, "크레딧이 없습니다")


def test_fixing_the_settings_wakes_jobs_that_were_resting(indexed):
    a = indexed.current()
    with a.db.raw_tx() as c:
        c.execute("insert into memory_jobs (account, kind, dedupe_key, status) values ('acct','dream','d','failed')")
        c.execute("insert into memory_jobs (account, kind, dedupe_key, run_after) values ('acct','dream','d', now() + interval '1 day')")
        c.execute("insert into memory_jobs (account, kind, dedupe_key, run_after) values ('acct','extract','e', now() + interval '1 day')")
    service.save_key(a, "openai", GOOD, "acct")
    with a.db.raw_tx() as c:
        rows = c.execute("select kind, run_after <= now() as due from memory_jobs where status='queued' order by id").fetchall()
    assert [(r["kind"], r["due"]) for r in rows] == [("dream", True), ("extract", False)]  # 조용해지길 기다리던 것은 그대로


def _states(app):
    return {p["id"]: p["status"] and p["status"]["state"] for p in service.view(app)["providers"]}


def _no_credit(pid):
    return ProviderError(pid, 429, "x", "credit_balance_exhausted")


def test_a_right_key_without_credit_is_saved_and_says_so(api, admin_h):
    Calls.refusing = {"openai": _no_credit("openai")}
    r = _save(api, admin_h, "keys/openai", key=GOOD)
    status = {p["id"]: p["status"] for p in r.json()["providers"]}
    assert r.status_code == 200 and status["openai"]["state"] == "no_credit" and status["openai"]["at"]
    assert status["gemini"] is None  # 키가 없는 회사에는 상태도 없다


def test_a_check_asks_every_company_with_a_key_and_says_what_each_answered(api, real, admin_h, make_key):
    for pid in PROVIDERS:
        _save(api, admin_h, f"keys/{pid}", key=GOOD)
    a = real.current()
    assert set(_states(a).values()) == {"ok"}
    Calls.refusing = {
        "openai": _no_credit("openai"),
        "anthropic": ProviderError("anthropic", 401, "x"),
        "gemini": ProviderError("gemini", 404, "model not found"),  # 회사는 답했다. 까닭만 모른다
    }
    assert api.post("/api/memory/ai/check", headers=make_key()).status_code == 403
    r = api.post("/api/memory/ai/check", headers=admin_h)
    assert r.status_code == 200 and "model not found" not in r.text
    assert _states(a) == {"openai": "no_credit", "anthropic": "key_refused", "gemini": "other", "voyage": "ok"}
    Calls.refusing = {}
    service.check(a, "acct")
    assert set(_states(a).values()) == {"ok"}


def test_a_new_key_does_not_inherit_what_the_old_one_was_told(api, real, admin_h):
    _save(api, admin_h, "keys/openai", key=GOOD)
    a = real.current()
    with a.db.raw_tx() as c:  # 앞 키로 받은 답
        c.execute("update memory_usage set created_at = now() - interval '1 hour'")
    assert _states(a)["openai"] is None
    Calls.refusing = {"openai": _no_credit("openai")}
    service.check(a, "acct")
    assert _states(a)["openai"] == "no_credit"
    Calls.refusing = {}
    _save(api, admin_h, "keys/openai", key=GOOD)
    assert _states(a)["openai"] == "ok"


def test_answers_that_are_old_or_were_refusals_do_not_count_as_ok(api, real, admin_h):
    _save(api, admin_h, "keys/voyage", key=GOOD)
    a = real.current()
    with a.db.raw_tx() as c:
        c.execute("update memory_ai_keys set updated_at = now() - interval '30 days'")
        c.execute("update memory_usage set created_at = now() - interval '8 days'")
        c.execute("insert into memory_usage (provider, model, purpose) values ('voyage', 'rank', 'rerank')")  # 거절당한 재정렬: 토큰 0
    assert _states(a)["voyage"] is None


def test_everyday_work_is_the_check(indexed):
    """단추를 누르지 않아도 일하다 거절당하면 적히고, 다시 답하면 저절로 풀린다."""
    a = indexed.current()
    assert _states(a)["gemini"] == "ok"
    service.save_embed(a, "gemini", "e1", "acct")
    broken = dataclasses.replace(PROVIDERS["gemini"], embedder=lambda k, m, web: _Broken())
    with pytest.MonkeyPatch.context() as m:
        m.setitem(PROVIDERS, "gemini", broken)
        assert "error" in runner.drain(a)[0]
    assert _states(a) == {"openai": "ok", "gemini": "no_credit", "anthropic": None, "voyage": None}
    with a.db.raw_tx() as c:
        c.execute("update memory_jobs set run_after = now() where status = 'queued'")
    runner.drain(a)
    assert _states(a)["gemini"] == "ok"
    _find(dataclasses.replace(a, embedder=_Broken()))  # 찾다가 거절당해도 적는다
    assert _states(a)["gemini"] == "no_credit"


def test_a_company_that_answers_again_wakes_the_work_it_had_stopped(indexed):
    a = indexed.current()

    def rest():
        with a.db.raw_tx() as c:
            c.execute("delete from memory_jobs")
            c.execute("insert into memory_jobs (account, kind, dedupe_key, status) values ('acct','dream','d','failed')")
            c.execute(
                "insert into memory_jobs (account, kind, dedupe_key, run_after) values ('acct','dream','d', now() + interval '1 day')"
            )

    def awake():
        with a.db.raw_tx() as c:
            return c.execute("select run_after <= now() as due from memory_jobs where status = 'queued'").fetchone()["due"]

    rest()
    service.check(a, "acct")
    assert not awake()  # 답하던 회사가 또 답했다. 쉬는 까닭은 따로 있다
    Calls.refusing = {"openai": _no_credit("openai")}
    service.check(a, "acct")
    assert not awake()
    Calls.refusing = {}
    service.check(a, "acct")
    assert awake()


def test_search_falls_back_to_words_when_the_provider_is_down(indexed, monkeypatch):
    a = indexed.current()
    a = dataclasses.replace(a, embedder=_Broken())
    assert len(_find(a)) == 5
    with pytest.raises(NotConfigured):
        dataclasses.replace(a, llm=container.MissingLLM()).llm.extract([], None, "")
    assert dream.enqueue_due(a) == 1
