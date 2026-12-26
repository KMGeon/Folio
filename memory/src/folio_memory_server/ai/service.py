"""AI 설정 보기·바꾸기. 저장하기 전에 고른 모델을 실제로 한 번 불러 본다."""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from folio_memory_server.admin import metering
from folio_memory_server.ai import config, crypto, reindex
from folio_memory_server.db.models import AiKey, Chunk, Job
from folio_memory_server.providers.base import DIM
from folio_memory_server.providers.registry import PROVIDERS, ProviderId, build_llm


class Refused(ValueError):
    """사람이 고칠 수 있는 까닭으로 저장하지 않았다. 글을 그대로 보여 준다."""


def view(app) -> dict[str, Any]:
    with app.db.tx() as s:
        cfg = config.load(s, app.settings)
        chunks, chars = s.execute(select(func.count(), func.coalesce(func.sum(func.char_length(Chunk.text)), 0)).select_from(Chunk)).one()
        switching = _switching(s, cfg.next_embed, chunks) if cfg.next_embed else None
    return {
        "fake": app.settings.fake_models,
        "can_save_keys": app.settings.secret_key is not None,
        "providers": [
            {
                "id": pid,
                "label": p.label,
                "llm": p.llm is not None,
                "embed": p.embedder is not None,
                "key": vars(cfg.info[pid]) if pid in cfg.info else None,
            }
            for pid, p in PROVIDERS.items()
        ],
        "llm": vars(cfg.llm) if cfg.llm else None,
        "embed": vars(cfg.embed) if cfg.embed else None,
        "switching": switching,
        "index": {"chunks": chunks, "chars": chars},
    }


def _switching(s: Session, target: config.EmbedChoice, total: int) -> dict:
    todo = s.scalar(select(func.count()).select_from(Chunk).where(reindex.left(target.label))) or 0
    error = s.scalar(select(Job.last_error).where(Job.kind == reindex.KIND, Job.status != "done").order_by(Job.id.desc()).limit(1))
    return {**vars(target), "done": total - todo, "total": total, "error": error.split("\n", 1)[0][:300] if error else None}


def _key(app, provider: ProviderId) -> str:
    with app.db.tx() as s:
        key = config.load(s, app.settings).keys.get(provider)
    if key is None:
        raise Refused(f"{PROVIDERS[provider].label} API 키를 먼저 넣어 주세요")
    return key


def models(app, provider: ProviderId) -> dict[str, list[str]]:
    with httpx.Client(timeout=20) as client:
        return PROVIDERS[provider].models(_key(app, provider), client)


def save_key(app, provider: ProviderId, key: str) -> None:
    secret = app.settings.secret_key
    if secret is None:
        raise Refused("서버에 MEMORY_SECRET_KEY가 없어 키를 저장할 수 없습니다. 서버 설정에 넣거나 키를 환경 변수로 주세요")
    key = key.strip()
    if not key.isascii() or not key.isprintable() or " " in key:
        raise Refused("API 키 모양이 아닙니다. 앞뒤에 다른 글자가 섞이지 않았는지 확인해 주세요")
    with httpx.Client(timeout=20) as client:
        PROVIDERS[provider].models(key, client)  # 틀린 키면 여기서 ProviderError
    values = {"sealed": crypto.seal(secret, provider, key), "hint": key[-4:], "updated_at": func.now()}
    with app.db.tx() as s:
        r = config.row(s, lock=True)
        s.execute(insert(AiKey).values(provider=provider, **values).on_conflict_do_update(index_elements=[AiKey.provider], set_=values))
        r.version += 1
        _wake(s)


def delete_key(app, provider: ProviderId) -> None:
    with app.db.tx() as s:
        r = config.row(s, lock=True)
        cfg = config.load(s, app.settings)
        used = {c.provider for c in (cfg.llm, cfg.embed, cfg.next_embed) if c}
        if cfg.llm:
            used.add(cfg.llm.dream_provider)
        if provider in used and not getattr(app.settings, PROVIDERS[provider].key_setting):
            raise Refused("지금 쓰는 회사의 키입니다. 다른 회사로 바꾼 뒤 지워 주세요")
        s.execute(delete(AiKey).where(AiKey.provider == provider))
        r.version += 1


def save_llm(app, choice: config.LlmChoice, account: str) -> None:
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
        r.llm_provider, r.extract_model = choice.provider, choice.extract_model
        r.dream_provider, r.dream_model = choice.dream_provider, choice.dream_model
        r.version += 1
        _wake(s)


def save_embed(app, provider: ProviderId, model: str, account: str) -> None:
    make = PROVIDERS[provider].embedder
    if make is None:
        raise Refused(f"{PROVIDERS[provider].label}에는 검색용 모델이 없습니다. 검색용은 OpenAI, Gemini, Voyage 가운데 골라 주세요")
    choice = config.EmbedChoice(provider, model)
    vecs, usage = make(_key(app, provider), model).embed(["연결 확인"], "query")
    if len(vecs[0]) != DIM:
        raise Refused(f"이 모델은 {DIM:,}차원 벡터를 내지 않아 쓸 수 없습니다 (받은 차원: {len(vecs[0]):,})")
    with app.db.tx() as s:
        usage.purpose = "check"
        metering.record_usage(s, usage, account, None)
        r = config.row(s, lock=True)
        r.next_embed_provider = r.next_embed_model = None
        if s.scalar(select(exists().where(Chunk.embed_model != choice.label))):
            cfg = config.load(s, app.settings)
            if cfg.embed != choice:
                r.next_embed_provider, r.next_embed_model = provider, model
            reindex.enqueue(s, app.settings.default_account)
        else:  # 색인이 비었거나 이미 이 모델이다 → 바로 바꾼다
            r.embed_provider, r.embed_model = provider, model
        r.version += 1
        _wake(s)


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
