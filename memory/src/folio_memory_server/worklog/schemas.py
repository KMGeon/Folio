"""한 일 응답 모양 (docs/CONTRACTS.md의 "한 일"). web의 타입을 여기서 만든다. 시각은 모두 설정한 시간대로 준다."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel


class WorkState(BaseModel):
    """이 날을 만드는 일이 어디까지 왔나. 화면은 이것만 보고 단추와 안내를 고른다."""

    making: bool
    failed: bool
    is_due: bool  # 화면이 저절로 만들기를 부를 때
    unread: int
    conversations: int
    generated_at: datetime | None  # 정리한 적이 없거나 비웠으면 null


class WorkSource(BaseModel):
    tool: str | None
    agent: str | None


class WorkBlock(BaseModel):
    """이어서 일한 묶음."""

    start: datetime
    end: datetime


class WorkStep(BaseModel):
    at: datetime
    text: str


class WorkNote(BaseModel):
    """그 일의 근거 줄에서 나온 노트."""

    id: int
    body: str


class WorkEntry(BaseModel):
    key: str
    profile: str
    title: str
    detail: str
    repo: str | None
    sources: list[WorkSource]
    start: datetime
    end: datetime
    minutes: int
    blocks: list[WorkBlock]
    outputs: list[str]
    is_done: bool
    steps: list[WorkStep]
    notes: list[WorkNote]


class WorkPoint(BaseModel):
    """남은 일이나 정한 것 하나. key는 그 말이 나온 한 일이다."""

    text: str
    day: date
    key: str


class WorklogDay(BaseModel):
    day: date
    today: date
    timezone: str
    starts_at: datetime
    ends_at: datetime
    state: WorkState
    summary: list[str]  # 칸마다 한 줄
    minutes: int
    entries: list[WorkEntry]
    todos: list[WorkPoint]
    decisions: list[WorkPoint]
    colors: list[str]  # 색을 입힐 저장소, 차례대로


class WorkBar(BaseModel):
    repo: str | None
    start: datetime
    end: datetime


class WorkWeekDay(BaseModel):
    day: date
    starts_at: datetime
    ends_at: datetime
    summary: list[str]
    minutes: int
    count: int
    conversations: int
    is_made: bool
    repos: list[str]
    bars: list[WorkBar]


class WorkLink(BaseModel):
    """그날의 한 일을 가리킨다."""

    day: date
    key: str
    title: str


class WorkProject(BaseModel):
    repo: str | None
    text: str
    minutes: int
    entries: list[WorkLink]


class WorklogWeek(BaseModel):
    week: date  # 월요일
    today: date
    timezone: str
    making: bool
    summary: list[str]
    minutes: int
    count: int
    days: list[WorkWeekDay]
    projects: list[WorkProject]
    todos: list[WorkPoint]
    decisions: list[WorkPoint]
    colors: list[str]
