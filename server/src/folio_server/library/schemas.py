"""What the library takes in: one doc, checked here so the web gets one readable Korean sentence."""

from typing import Annotated

from fastapi import HTTPException
from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from folio_server.library.repo import LibraryKind

MAX_DOC_BYTES = 512 * 1024
_Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
_FileName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
_Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]


class DocFile(BaseModel):
    name: _FileName
    body: str


class DocBody(BaseModel):
    title: _Title
    kind: LibraryKind
    summary: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    tags: list[_Tag] = Field(default_factory=list, max_length=12)
    files: list[DocFile] = Field(min_length=1, max_length=40)

    @field_validator("tags")
    @classmethod
    def _unique_tags(cls, tags: list[str]) -> list[str]:
        # Keep the first spelling of each tag; "#git" and "git" are the same tag.
        seen: dict[str, str] = {}
        for tag in tags:
            clean = tag.lstrip("#").strip()
            if clean and clean.lower() not in seen:
                seen[clean.lower()] = clean
        return list(seen.values())

    @model_validator(mode="after")
    def _files_fit(self) -> "DocBody":
        names = [f.name for f in self.files]
        if len(set(names)) != len(names):
            raise ValueError("문서 이름이 겹칩니다")
        if sum(len(f.body.encode()) for f in self.files) > MAX_DOC_BYTES:
            raise ValueError("글 하나는 512KB를 넘을 수 없습니다")
        return self


_FIELD_NAMES = {
    "title": "제목",
    "kind": "종류",
    "summary": "요약",
    "tags": "태그",
    "files": "문서",
}


def parse(raw: object) -> DocBody:
    """Validates the body here so the web gets one readable Korean sentence, not a list."""
    try:
        return DocBody.model_validate(raw)
    except ValidationError as e:
        err = e.errors()[0]
        loc = err.get("loc") or ()
        if err.get("type") == "value_error":
            detail = str(err.get("ctx", {}).get("error") or err.get("msg"))
        else:
            field = _FIELD_NAMES.get(str(loc[0]), "입력") if loc else "입력"
            detail = f"{field} 값을 확인해 주세요"
        raise HTTPException(status_code=422, detail=detail) from None


# ---------- answers ----------


class DocFileOut(BaseModel):
    name: str
    body: str


class LibraryDocOut(BaseModel):
    """One doc as the library gives it back."""

    id: str
    title: str
    kind: LibraryKind
    summary: str
    tags: list[str]
    files: list[DocFileOut]
    created_at: str
    updated_at: str


class LibraryCounts(BaseModel):
    """How many docs each shelf holds; every kind is there, zero included."""

    skill: int
    guide: int
    note: int
