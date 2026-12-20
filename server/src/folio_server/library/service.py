"""Library rules: no credentials in a doc, and a principle's source is one of the owner's books."""

from fastapi import HTTPException

from folio_server.library import repo
from folio_server.library.schemas import DocBody
from folio_server.shared.secret_scan import find_secret


def bad_source() -> HTTPException:
    return HTTPException(status_code=422, detail="출처로 고른 책을 찾을 수 없습니다")


def fields_of(body: DocBody) -> dict:
    hit = find_secret([(f.name, f.body) for f in body.files] + [("요약", body.summary), ("출처 메모", body.source_note)])
    if hit:
        raise HTTPException(
            status_code=422,
            detail=f"{hit.file} {hit.line}번째 줄에 {hit.label}처럼 보이는 값이 있어 저장하지 않았습니다. 지운 뒤 다시 저장해 주세요",
        )
    # mode="json": the day and the source id go to the store as plain strings.
    return body.model_dump(mode="json")


async def check_source(s, account_id: str, fields: dict, *, self_id: str | None = None) -> None:
    """A principle's source has to be one of the owner's own books (and never the doc itself)."""
    source_id = fields["source_id"]
    if source_id is None:
        return
    book = None if source_id == self_id else await repo.get_doc(s, account_id, source_id)
    if book is None or book.kind != "book":
        raise bad_source()
