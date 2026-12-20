import uuid
from dataclasses import asdict

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response

from folio_server.auth.deps import account_owner
from folio_server.auth.principal import Principal
from folio_server.library import repo
from folio_server.library.schemas import LibraryCounts, LibraryDocOut, parse
from folio_server.library.service import bad_source, check_source, fields_of
from folio_server.shared.errors import StoreConflict, StoreUnavailable

router = APIRouter()

_NO_STORE = {"Cache-Control": "no-store"}


def _unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail="저장소에 연결할 수 없습니다")


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="글을 찾을 수 없습니다")


def _doc_id(raw: str) -> str:
    try:
        return str(uuid.UUID(raw))
    except ValueError:
        raise _not_found() from None


@router.get("/api/library", response_model=list[LibraryDocOut])
async def list_docs(request: Request, response: Response, p: Principal = Depends(account_owner)) -> list[dict]:
    response.headers.update(_NO_STORE)
    try:
        async with request.app.state.db.tx() as s:
            docs = await repo.list_docs(s, p.account_id)
    except StoreUnavailable:
        raise _unavailable() from None
    return [asdict(d) for d in docs]


# Declared before "/api/library/{doc_id}": otherwise "counts" would be read as a doc id.
@router.get("/api/library/counts", response_model=LibraryCounts)
async def count_docs(request: Request, response: Response, p: Principal = Depends(account_owner)) -> dict[str, int]:
    """How many docs each shelf holds; every kind is there, zero included."""
    response.headers.update(_NO_STORE)
    try:
        async with request.app.state.db.tx() as s:
            return await repo.count_docs(s, p.account_id)
    except StoreUnavailable:
        raise _unavailable() from None


@router.get("/api/library/{doc_id}", response_model=LibraryDocOut)
async def get_doc(doc_id: str, request: Request, response: Response, p: Principal = Depends(account_owner)) -> dict:
    response.headers.update(_NO_STORE)
    canonical = _doc_id(doc_id)
    try:
        async with request.app.state.db.tx() as s:
            doc = await repo.get_doc(s, p.account_id, canonical)
    except StoreUnavailable:
        raise _unavailable() from None
    if doc is None:
        raise _not_found()
    return asdict(doc)


@router.post("/api/library", status_code=201, response_model=LibraryDocOut)
async def create_doc(request: Request, raw: object = Body(...), p: Principal = Depends(account_owner)) -> dict:
    fields = fields_of(parse(raw))
    try:
        async with request.app.state.db.tx() as s:
            await check_source(s, p.account_id, fields)
            doc = await repo.create_doc(s, p.account_id, fields)
    except StoreUnavailable:
        raise _unavailable() from None
    except StoreConflict:
        # The book was deleted between the check and the write: the foreign key said no.
        raise bad_source() from None
    return asdict(doc)


@router.put("/api/library/{doc_id}", response_model=LibraryDocOut)
async def update_doc(doc_id: str, request: Request, raw: object = Body(...), p: Principal = Depends(account_owner)) -> dict:
    canonical = _doc_id(doc_id)
    fields = fields_of(parse(raw))
    try:
        async with request.app.state.db.tx() as s:
            await check_source(s, p.account_id, fields, self_id=canonical)
            doc = await repo.update_doc(s, p.account_id, canonical, fields)
    except StoreUnavailable:
        raise _unavailable() from None
    except StoreConflict:
        raise bad_source() from None
    if doc is None:
        raise _not_found()
    return asdict(doc)


@router.delete("/api/library/{doc_id}", status_code=204)
async def delete_doc(doc_id: str, request: Request, p: Principal = Depends(account_owner)) -> Response:
    canonical = _doc_id(doc_id)
    try:
        async with request.app.state.db.tx() as s:
            deleted = await repo.delete_doc(s, p.account_id, canonical)
    except StoreUnavailable:
        raise _unavailable() from None
    if not deleted:
        raise _not_found()
    return Response(status_code=204)
