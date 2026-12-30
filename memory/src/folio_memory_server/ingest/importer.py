"""mem0 JSONL → legacy 에피소드 대량 가져오기 (128개씩 임베딩 후 한 번에 쓰기)."""

from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from folio_memory_server.db.models import Episode
from folio_memory_server.ingest import chunks
from folio_memory_server.shared import metering

PROFILE_FROM_DOMAIN = {"company": "work"}


def iter_jsonl(path):
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line.startswith("{"):
                yield json.loads(line)


def import_mem0(app, path: str, account: str, profile_from: str = "domain", batch: int = 128, limit: int | None = None) -> dict:
    read = imported = 0
    buf: list[dict] = []

    def flush():
        nonlocal imported
        if not buf:
            return
        keys = [f"mem0:{m['id']}" for m in buf]
        with app.db.tx() as s:
            have = set(s.scalars(select(Episode.idempotency_key).where(Episode.account == account, Episode.idempotency_key.in_(keys))))
        todo = [m for m in buf if f"mem0:{m['id']}" not in have and (m.get("memory") or "").strip()]
        texts = [chunks.chunk_text(m["memory"]) for m in todo]
        flat = [t for ts in texts for t in ts]
        vecs = metering.embed(app, flat, "document", account, None)
        with app.db.tx() as s:
            k = 0
            for m, ts in zip(todo, texts, strict=False):
                md = m.get("metadata") or {}
                if profile_from == "user_id":
                    prof = m["user_id"]
                else:
                    prof = PROFILE_FROM_DOMAIN.get(str(md.get("domain") or ""), "personal")
                new_id = s.scalar(
                    insert(Episode)
                    .values(
                        account=account,
                        profile=prof,
                        agent=md.get("agent") or md.get("source") or "mem0",
                        repo=md.get("repo"),
                        kind="legacy",
                        body=m["memory"].strip(),
                        idempotency_key=f"mem0:{m['id']}",
                        content_hash=chunks.sha(m["memory"].strip()),
                        occurred_at=m.get("created_at"),
                    )
                    .on_conflict_do_nothing(index_elements=[Episode.account, Episode.idempotency_key])
                    .returning(Episode.id)
                )
                if new_id is not None:
                    chunks.insert_chunks(
                        s,
                        account=account,
                        profile=prof,
                        source_type="episode",
                        source_id=new_id,
                        texts=ts,
                        vectors=vecs[k : k + len(ts)],
                        model=app.embedder.model,
                        agent=md.get("agent"),
                        repo=md.get("repo"),
                        occurred_at=m.get("created_at"),
                    )
                    imported += 1
                k += len(ts)
        buf.clear()

    for m in iter_jsonl(path):
        if limit and read >= limit:
            break
        read += 1
        buf.append(m)
        if len(buf) >= batch:
            flush()
    flush()
    return {"read": read, "imported": imported}
