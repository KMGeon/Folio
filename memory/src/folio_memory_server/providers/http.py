"""AI 회사 API 부르기: 다시 시도와 오류 모양을 한 곳에. 키는 머리글로만 보내고 오류 글에서는 가린다."""

from __future__ import annotations

import time
from typing import Any

import httpx

from folio_memory.redaction import redact

ATTEMPTS = 3
RETRY_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504, 529})


class ProviderError(RuntimeError):
    """AI 회사가 거절했거나 닿지 않는다. message는 그대로 화면에 보여도 된다 (키는 가렸다)."""

    def __init__(self, label: str, status: int | None, message: str):
        super().__init__(f"{label}: {message}" + (f" (HTTP {status})" if status else ""))
        self.status = status


def _message(r: httpx.Response) -> str:
    try:
        body = r.json()
        err = body.get("error") if isinstance(body, dict) else None
        msg = err.get("message") if isinstance(err, dict) else None
        msg = msg or (body.get("detail") if isinstance(body, dict) else None)
    except ValueError:
        msg = None
    return redact(str(msg or "요청이 거절되었습니다"))[:500]


def call(
    client: httpx.Client, label: str, method: str, url: str, *, headers: dict[str, str], json: Any = None, params: dict | None = None
) -> dict:
    """JSON 하나를 주고받는다. 붐비거나(429) 잠깐 아픈 서버(5xx)는 쉬었다 다시, 나머지는 ProviderError."""
    for attempt in range(ATTEMPTS):
        last = attempt == ATTEMPTS - 1
        try:
            r = client.request(method, url, headers=headers, json=json, params=params)
        except httpx.TimeoutException:
            raise ProviderError(label, None, "응답이 너무 늦습니다") from None  # 이미 돈이 나갔을 수 있어 다시 보내지 않는다
        except httpx.TransportError:
            if last:
                raise ProviderError(label, None, "연결할 수 없습니다") from None
            time.sleep(0.5 * 2**attempt)
            continue
        if r.status_code in RETRY_STATUS and not last:
            time.sleep(2**attempt)
            continue
        if r.is_error:
            raise ProviderError(label, r.status_code, _message(r))
        try:
            body = r.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise ProviderError(label, r.status_code, "답을 이해할 수 없습니다")
        return body
    raise AssertionError("unreachable")
