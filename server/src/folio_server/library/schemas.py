"""What the library takes in: one doc, checked here so the web gets one readable Korean sentence."""

import re
import uuid
from datetime import date
from typing import Annotated, Literal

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

# Fields that belong to one kind only. Sent with any other kind they are dropped unread,
# so a doc whose kind changes on edit loses them instead of being refused.
_KIND_FIELDS: dict[str, frozenset[str]] = {
    "book": frozenset({"author", "reading_status", "finished_on"}),
    "principle": frozenset({"source_id", "source_note"}),
}
_ALL_KIND_FIELDS = frozenset().union(*_KIND_FIELDS.values())
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class DocFile(BaseModel):
    name: _FileName
    body: str


class DocBody(BaseModel):
    title: _Title
    kind: LibraryKind
    summary: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    tags: list[_Tag] = Field(default_factory=list, max_length=12)
    files: list[DocFile] = Field(min_length=1, max_length=40)
    # A book.
    author: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    reading_status: Literal["todo", "reading", "done"] | None = None
    finished_on: date | None = None
    # A principle. That the source is one of the owner's books is checked against the store.
    source_id: uuid.UUID | None = None
    source_note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""

    @model_validator(mode="before")
    @classmethod
    def _only_fields_of_this_kind(cls, raw: object) -> object:
        if not isinstance(raw, dict):
            return raw
        kind = raw.get("kind")
        own = _KIND_FIELDS.get(kind, frozenset()) if isinstance(kind, str) else frozenset()
        return {k: v for k, v in raw.items() if k not in _ALL_KIND_FIELDS or k in own}

    @field_validator("reading_status", "source_id", mode="before")
    @classmethod
    def _an_empty_box_is_nothing(cls, value: object) -> object:
        """A form sends "" for a selector nobody touched: the same as null."""
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("finished_on", mode="before")
    @classmethod
    def _a_day(cls, value: object) -> object:
        """Only "YYYY-MM-DD", and a day that exists. An empty date box is no day."""
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        if isinstance(value, str) and _DAY.fullmatch(value.strip()):
            try:
                return date.fromisoformat(value.strip())
            except ValueError:
                pass
        raise ValueError("다 읽은 날은 2026-11-20처럼 적어 주세요")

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

    @model_validator(mode="after")
    def _a_book_is_somewhere_in_its_reading(self) -> "DocBody":
        if self.kind == "book":
            self.reading_status = self.reading_status or "todo"
            if self.reading_status != "done":
                self.finished_on = None
        return self


_FIELD_NAMES = {
    "title": "제목",
    "kind": "종류",
    "summary": "요약",
    "tags": "태그",
    "files": "문서",
    "author": "지은이",
    "reading_status": "읽기 상태",
    "finished_on": "다 읽은 날",
    "source_id": "출처",
    "source_note": "출처 메모",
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
    author: str = Field(description="A book's author; empty for every other kind")
    reading_status: Literal["todo", "reading", "done"] | None = Field(description="A book only")
    finished_on: str | None = Field(description='"YYYY-MM-DD", a book that is done only')
    source_id: str | None = Field(description="A principle's source book")
    source_note: str
    created_at: str
    updated_at: str


class LibraryCounts(BaseModel):
    """How many docs each shelf holds; every kind is there, zero included."""

    skill: int
    guide: int
    note: int
    book: int
    principle: int
