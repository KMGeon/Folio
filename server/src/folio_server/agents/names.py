"""What an agent may be called. The same shape as memory's brief scopes, so every agent can have its own part."""

import re

_SHAPE = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
ME = "me"  # the account's owner, writing from the web
RESERVED = frozenset({ME, "shared"})
BAD_NAME = "에이전트 이름은 영어 소문자·숫자·하이픈으로 40자까지입니다 (예: laptop). 'me'와 'shared'는 쓸 수 없습니다"


def retired_text(name: str) -> str:
    return f"'{name}'은(는) 꺼 둔 에이전트입니다. folio 웹의 우편함에서 다시 켤 수 있습니다"


def is_shaped(value: str) -> bool:
    return _SHAPE.fullmatch(value) is not None


def is_agent_name(value: str) -> bool:
    return is_shaped(value) and value not in RESERVED


def checked_name(value: str) -> str:
    """For request bodies: the name as it is, or a ValueError that says what a name looks like."""
    if not is_agent_name(value):
        raise ValueError(BAD_NAME)
    return value
