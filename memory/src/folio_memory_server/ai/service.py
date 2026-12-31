"""AI 설정 보기·바꾸기. 저장하기 전에 고른 모델을 실제로 한 번 불러 본다."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from folio_memory_server.ai import config, crypto, reindex, status
from folio_memory_server.db.models import AiKey, AiSettings, Chunk, Job
from folio_memory_server.providers.base import DIM, Usage
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.providers.registry import PROVIDERS, LlmChoice, ProviderId, build_llm
from folio_memory_server.shared import metering
from folio_memory_server.shared.app import App


class Refused(ValueError):
    """사람이 고칠 수 있는 까닭으로 저장하지 않았다. 글을 그대로 보여 준다."""


def view(app: App) -> dict[str, Any]:
    with app.db.tx() as s:
        cfg = config.load(s, app.settings)
        chunks, chars = s.execute(select(func.count(), func.coalesce(func.sum(func.char_length(Chunk.text)), 0)).select_from(Chunk)).one()
        switching = _switching(s, cfg.next_embed, chunks) if cfg.next_embed else None
        answers = status.load(s)
    return {
        "fake": app.settings.fake_models,
        "can_save_keys": app.settings.secret_key is not None,
        "providers": [
            {
                "id": pid,
                "label": p.label,
                "llm": p.llm is not None,
                "embed": p.embedder is not None,
                "rerank": p.reranker is not None,
                "preset": vars(p.preset) if p.preset else None,
                "key": vars(cfg.info[pid]) if pid in cfg.info else None,
                "status": vars(answers[pid]) if pid in cfg.keys and pid in answers else None,
            }
            for pid, p in PROVIDERS.items()
        ],
        "llm": vars(cfg.llm) if cfg.llm else None,
        "embed": vars(cfg.embed) if cfg.embed else None,
        "rerank": vars(cfg.rerank) if cfg.rerank else None,
        "switching": switching,
        "index": {"chunks": chunks, "chars": chars},
    }


def _switching(s: Session, target: config.EmbedChoice, total: int) -> dict:
    todo = s.scalar(select(func.count()).select_from(Chunk).where(reindex.left(target.label))) or 0
    error = s.scalar(select(Job.last_error).where(Job.kind == reindex.KIND, Job.status != "done").order_by(Job.id.desc()).limit(1))
    return {**vars(target), "done": total - todo, "total": total, "error": error.split("\n", 1)[0][:300] if error else None}


def _key(app: App, provider: ProviderId) -> str:
    with app.db.tx() as s:
        key = config.load(s, app.settings).keys.get(provider)
    if key is None:
        raise Refused(f"{PROVIDERS[provider].label} API 키를 먼저 넣어 주세요")
    return key


def models(app: App, provider: ProviderId) -> dict[str, list[str]]:
    with httpx.Client(timeout=20) as client:
        return PROVIDERS[provider].models(_key(app, provider), client)


def _checked_key(app: App, provider: ProviderId, key: str) -> str:
    """저장해도 되는 키인지 회사에 물어본다. 틀린 키면 ProviderError."""
    if app.settings.secret_key is None:
        raise Refused("서버에 MEMORY_SECRET_KEY가 없어 키를 저장할 수 없습니다. 서버 설정에 넣거나 키를 환경 변수로 주세요")
    key = key.strip()
    if not key.isascii() or not key.isprintable() or " " in key:
        raise Refused("API 키 모양이 아닙니다. 앞뒤에 다른 글자가 섞이지 않았는지 확인해 주세요")
    with httpx.Client(timeout=20) as client:
        PROVIDERS[provider].models(key, client)
    return key


def _store_key(s: Session, app: App, provider: ProviderId, key: str) -> None:
    secret = app.settings.secret_key
    assert secret is not None  # _checked_key가 먼저 확인한다
    values = {"sealed": crypto.seal(secret.get_secret_value(), provider, key), "hint": key[-4:], "updated_at": func.now()}
    s.execute(insert(AiKey).values(provider=provider, **values).on_conflict_do_update(index_elements=[AiKey.provider], set_=values))
    status.forget(s, provider)


def save_key(app: App, provider: ProviderId, key: str, account: str) -> None:
    """맞는 키면 저장한다. 잔액이 없는 키도 맞는 키다: 저장하고, 잔액이 없다는 것은 상태로 알린다."""
    key = _checked_key(app, provider, key)
    answer = _ping(provider, key)
    with app.db.tx() as s:
        r = config.row(s, lock=True)
        _store_key(s, app, provider, key)
        _record(s, provider, answer, account)
        r.version += 1
        _wake(s)


def check(app: App, account: str) -> None:
    """키가 있는 회사마다 가장 싼 요청을 한 번씩 보내 지금 답하는지 본다. 거절하던 회사가 답하면 쉬던 작업을 깨운다."""
    if app.settings.fake_models:
        return
    with app.db.tx() as s:
        keys = config.load(s, app.settings).keys
    with ThreadPoolExecutor(max_workers=len(PROVIDERS)) as pool:
        answers = dict(zip(keys, pool.map(_ping, keys, keys.values()), strict=True))
    with app.db.tx() as s:
        before = status.load(s)
        for provider, answer in answers.items():
            _record(s, provider, answer, account)
        if any(isinstance(a, Usage) and p in before and before[p].state != "ok" for p, a in answers.items()):
            _wake(s)


def _ping(provider: ProviderId, key: str) -> Usage | ProviderError:
    try:
        return PROVIDERS[provider].ping(key)
    except ProviderError as e:
        return e


def _record(s: Session, provider: ProviderId, answer: Usage | ProviderError, account: str) -> None:
    if isinstance(answer, Usage):
        metering.record_usage(s, answer, account, None)
    else:
        status.refused(s, provider, answer.reason or "other")


def setup(app: App, provider: ProviderId, new_keys: dict[ProviderId, str], account: str) -> None:
    """회사 하나와 키로 정리와 검색을 한 번에 켠다. 키와 모델이 모두 맞을 때만 한꺼번에 저장한다.

    검색용 모델이 이미 있으면 바꾸지 않는다: 바꾸면 모든 기억을 다시 보내 색인을 만들어야 하므로 save_embed로 따로 고른다.
    """
    preset = PROVIDERS[provider].preset
    if preset is None:
        raise Refused(f"{PROVIDERS[provider].label}에는 정리용 모델이 없습니다")
    with app.db.tx() as s:
        cfg = config.load(s, app.settings)
    embed = None if cfg.embed or cfg.next_embed else config.EmbedChoice(preset.embed_provider, preset.embed_model)
    have = {**cfg.keys, **new_keys}
    if provider not in have:
        raise Refused(f"{PROVIDERS[provider].label} API 키를 넣어 주세요")
    if embed and embed.provider not in have:
        label = PROVIDERS[embed.provider].label
        raise Refused(f"{PROVIDERS[provider].label}에는 검색용 모델이 없어 {label} API 키가 하나 더 필요합니다")

    checked: dict[ProviderId, str] = {pid: _checked_key(app, pid, key) for pid, key in new_keys.items()}
    keys: dict[ProviderId, str] = {**cfg.keys, **checked}
    if cfg.llm and cfg.llm.provider == cfg.llm.dream_provider == provider:
        llm = cfg.llm  # 같은 회사에 키만 더했다. 손으로 고른 모델을 기본값으로 되돌리지 않는다
    else:
        llm = LlmChoice(provider, preset.extract_model, provider, preset.dream_model)
    usages = build_llm(keys, llm).check()
    if embed:
        usages.append(_check_embed(keys[embed.provider], embed))

    with app.db.tx() as s:
        r = config.row(s, lock=True)
        for u in usages:
            metering.record_usage(s, u, account, None)
        for pid, key in checked.items():
            _store_key(s, app, pid, key)
        _set_llm(r, llm)
        if embed and not (r.embed_provider or r.next_embed_provider):  # 확인하는 사이에 누가 골랐으면 그대로 둔다
            _set_embed(s, app, r, embed)
        r.version += 1
        _wake(s)


def delete_key(app: App, provider: ProviderId) -> None:
    with app.db.tx() as s:
        r = config.row(s, lock=True)
        cfg = config.load(s, app.settings)
        used = {c.provider for c in (cfg.llm, cfg.embed, cfg.next_embed) if c}
        if cfg.llm:
            used.add(cfg.llm.dream_provider)
        if provider in used and not getattr(app.settings, PROVIDERS[provider].key_setting):
            raise Refused("지금 쓰는 회사의 키입니다. 다른 회사로 바꾼 뒤 지워 주세요")
        s.execute(delete(AiKey).where(AiKey.provider == provider))
        status.forget(s, provider)
        r.version += 1


def save_llm(app: App, choice: LlmChoice, account: str) -> None:
    keys: dict[ProviderId, str] = {}
    for provider in (choice.provider, choice.dream_provider):
        if PROVIDERS[provider].llm is None:
            raise Refused(f"{PROVIDERS[provider].label}에는 정리용 모델이 없습니다")
        keys[provider] = _key(app, provider)
    usages = build_llm(keys, choice).check()
    with app.db.tx() as s:
        for u in usages:
            metering.record_usage(s, u, account, None)
        r = config.row(s, lock=True)
        _set_llm(r, choice)
        r.version += 1
        _wake(s)


def _set_llm(r: AiSettings, choice: LlmChoice) -> None:
    r.llm_provider, r.extract_model = choice.provider, choice.extract_model
    r.dream_provider, r.dream_model = choice.dream_provider, choice.dream_model


def save_embed(app: App, provider: ProviderId, model: str, account: str) -> None:
    if PROVIDERS[provider].embedder is None:
        raise Refused(f"{PROVIDERS[provider].label}에는 검색용 모델이 없습니다. 검색용은 OpenAI, Gemini, Voyage 가운데 골라 주세요")
    choice = config.EmbedChoice(provider, model)
    usage = _check_embed(_key(app, provider), choice)
    with app.db.tx() as s:
        metering.record_usage(s, usage, account, None)
        r = config.row(s, lock=True)
        _set_embed(s, app, r, choice)
        r.version += 1
        _wake(s)


def _check_embed(key: str, choice: config.EmbedChoice) -> Usage:
    make = PROVIDERS[choice.provider].embedder
    assert make is not None
    vecs, usage = make(key, choice.model, None).embed(["연결 확인"], "query")
    if len(vecs[0]) != DIM:
        raise Refused(f"이 모델은 {DIM:,}차원 벡터를 내지 않아 쓸 수 없습니다 (받은 차원: {len(vecs[0]):,})")
    usage.purpose = "check"
    return usage


def _set_embed(s: Session, app: App, r: AiSettings, choice: config.EmbedChoice) -> None:
    """검색용 모델을 정한다. 다른 모델로 만든 색인이 있으면 다시 만들 작업을 걸고, 그동안은 옛 모델로 찾는다."""
    r.next_embed_provider = r.next_embed_model = None
    if s.scalar(select(exists().where(Chunk.embed_model != choice.label))):
        if config.load(s, app.settings).embed != choice:
            r.next_embed_provider, r.next_embed_model = choice.provider, choice.model
        reindex.enqueue(s, app.settings.default_account)
    else:  # 색인이 비었거나 이미 이 모델이다 → 바로 바꾼다
        r.embed_provider, r.embed_model = choice.provider, choice.model


def _wake(s: Session) -> None:
    """설정을 고쳤으니, 거듭 실패해 쉬던 작업을 바로 다시 돌린다."""
    failed = aliased(Job)
    s.execute(
        update(Job)
        .where(
            Job.status == "queued",
            Job.run_after > func.now(),
            exists().where(failed.dedupe_key == Job.dedupe_key, failed.status == "failed"),
        )
        .values(run_after=func.now())
    )
