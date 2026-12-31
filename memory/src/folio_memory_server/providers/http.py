"""AI 회사 API 부르기: 다시 시도와 오류 모양을 한 곳에. 키는 머리글로만 보내고 오류 글에서는 가린다."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any, Literal

import httpx

from folio_memory.redaction import redact

ATTEMPTS = 3
RETRY_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504, 529})
Reason = Literal["key_refused", "rate_limited", "unreachable"]


class ProviderError(RuntimeError):
    """AI 회사가 거절했거나 닿지 않는다. message는 그대로 화면에 보여도 된다 (키는 가렸다).

    code는 회사가 거절한 까닭에 붙인 이름이다 (없으면 None). 글은 바뀔 수 있어, 까닭을 가릴 때는 code와 status를 먼저 본다."""

    def __init__(self, label: str, status: int | None, message: str, code: str | None = None):
        super().__init__(f"{label}: {message}" + (f" (HTTP {status})" if status else ""))
        self.status, self.message, self.code = status, message, code

    @property
    def reason(self) -> Reason | None:
        """사람이 할 일이 갈리는 까닭: 키를 고친다 · 한도를 본다 · 기다린다. 요청 쪽 문제면 None."""
        if self.status in (401, 403) or self.code == "API_KEY_INVALID":
            return "key_refused"
        if self.status in (402, 429):
            return "rate_limited"
        if self.status is None or self.status == 408 or self.status >= 500:
            return "unreachable"
        return None


def _refusal(r: httpx.Response) -> tuple[str, str | None]:
    """거절 응답에서 (보여 줄 글, 오류 코드)."""
    msg = code = None
    try:
        body = r.json()
        err = body.get("error") if isinstance(body, dict) else None
        if isinstance(err, dict):
            msg, code = err.get("message"), err.get("code")
            if not isinstance(code, str):  # Google은 code에 HTTP 숫자를, 까닭의 이름은 details에 적는다
                code = next((d["reason"] for d in err.get("details") or [] if isinstance(d, dict) and d.get("reason")), None)
        msg = msg or (body.get("detail") if isinstance(body, dict) else None)
    except ValueError:
        pass
    return redact(str(msg or "요청이 거절되었습니다"))[:500], code if isinstance(code, str) else None


def call(
    client: httpx.Client,
    label: str,
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    json: Any = None,
    params: dict | None = None,
    refused: Callable[[ProviderError], ProviderError] | None = None,
) -> dict:
    """JSON 하나를 주고받는다. 붐비거나(429) 잠깐 아픈 서버(5xx)는 쉬었다 다시, 나머지는 ProviderError.

    refused: 거절 응답으로 만든 오류를 회사마다 더 좁은 오류로 바꾼다 (예: 입력이 너무 길다는 거절).
    """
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
            error = ProviderError(label, r.status_code, *_refusal(r))
            raise refused(error) if refused else error
        try:
            body = r.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise ProviderError(label, r.status_code, "답을 이해할 수 없습니다")
        return body
    raise AssertionError("unreachable")
