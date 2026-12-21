"""SQL for app.library_docs. Every call is fenced by the owner's account id."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal, get_args

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from folio_server.db.models import LibraryDoc as DocRow
from folio_server.shared.rows import plain

# The shelves of the library, in the order the web shows them.
LibraryKind = Literal["skill", "guide", "note"]
LIBRARY_KINDS: tuple[str, ...] = get_args(LibraryKind)


@dataclass(frozen=True)
class LibraryDoc:
    id: str
    title: str
    kind: str
    summary: str
    tags: list[str]
    files: list[dict]
    created_at: str
    updated_at: str


def _doc(r: DocRow) -> LibraryDoc:
    return LibraryDoc(
        id=str(r.id),
        title=r.title,
        kind=r.kind,
        summary=r.summary or "",
        tags=list(r.tags or []),
        files=list(r.files),
        created_at=plain(r.created_at),
        updated_at=plain(r.updated_at),
    )


def _owned(account_id: str, doc_id: str):
    return (DocRow.id == uuid.UUID(doc_id), DocRow.account_id == uuid.UUID(account_id))


async def list_docs(s: AsyncSession, account_id: str) -> list[LibraryDoc]:
    rows = await s.scalars(select(DocRow).where(DocRow.account_id == uuid.UUID(account_id)).order_by(DocRow.updated_at.desc(), DocRow.id))
    return [_doc(r) for r in rows]


async def count_docs(s: AsyncSession, account_id: str) -> dict[str, int]:
    """How many docs of each kind the owner has; every kind is there, zero included."""
    rows = await s.execute(select(DocRow.kind, func.count()).where(DocRow.account_id == uuid.UUID(account_id)).group_by(DocRow.kind))
    counts = dict.fromkeys(LIBRARY_KINDS, 0)
    for kind, n in rows:
        if kind in counts:
            counts[kind] = n
    return counts


async def get_doc(s: AsyncSession, account_id: str, doc_id: str) -> LibraryDoc | None:
    row = await s.scalar(select(DocRow).where(*_owned(account_id, doc_id)))
    return _doc(row) if row else None


async def create_doc(s: AsyncSession, account_id: str, fields: dict) -> LibraryDoc:
    row = DocRow(account_id=uuid.UUID(account_id), **fields)
    s.add(row)
    await s.flush()
    await s.refresh(row)
    return _doc(row)


async def update_doc(s: AsyncSession, account_id: str, doc_id: str, fields: dict) -> LibraryDoc | None:
    row = await s.scalar(update(DocRow).where(*_owned(account_id, doc_id)).values(**fields, updated_at=func.now()).returning(DocRow))
    return _doc(row) if row else None


async def delete_doc(s: AsyncSession, account_id: str, doc_id: str) -> bool:
    gone = await s.scalar(delete(DocRow).where(*_owned(account_id, doc_id)).returning(DocRow.id))
    return gone is not None
