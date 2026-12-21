"""Library rule: no credentials in a doc."""

from fastapi import HTTPException

from folio_server.library.schemas import DocBody
from folio_server.shared.secret_scan import find_secret


def fields_of(body: DocBody) -> dict:
    hit = find_secret([(f.name, f.body) for f in body.files] + [("요약", body.summary)])
    if hit:
        raise HTTPException(
            status_code=422,
            detail=f"{hit.file} {hit.line}번째 줄에 {hit.label}처럼 보이는 값이 있어 저장하지 않았습니다. 지운 뒤 다시 저장해 주세요",
        )
    return body.model_dump(mode="json")
