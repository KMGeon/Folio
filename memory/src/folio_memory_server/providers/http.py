"""AI 회사 API 부르기: 다시 시도와 오류 모양을 한 곳에. 키는 머리글로만 보내고 오류 글에서는 가린다."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any, Literal

import httpx

from folio_memory.redaction import redact

ATTEMPTS = 3
# 찾기는 몇십 초에 한 번씩 온다. 기본값(5초)이면 그때마다 연결을 새로 맺느라 한 번에 50ms쯤을 더 쓴다
KEEP = httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=60.0)
RETRY_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504, 529})
Reason = Literal["no_credit", "key_refused", "rate_limited", "unreachable"]

# 잔액이 없거나 정해 둔 지출 한도에 닿았다는 거절. 잠깐 쉬어서는 풀리지 않고, 사람이 그 회사의 결제 화면에서 고친다.
NO_CREDIT_CODES = frozenset(
    {
        "credit_balance_exhausted",  # 여기부터 OpenAI
        "organization_spend_limit_exceeded",
        "project_spend_limit_exceeded",
        "api_key_spend_limit_exceeded",
        "organization_usage_limit_exceeded",
        "insufficient_quota",
        "enforced_spend_limit_reached",  # Anthropic
    }
)
# 코드 없이 글로만 알려 주는 거절. 글이 바뀌면 전처럼 다른 까닭으로 읽힌다
NO_CREDIT_WORDS = (
    "credit balance is too low",  # Anthropic 400
    "you have reached your specified",  # Anthropic 400: 스스로 정한 지출 한도
    "prepayment credits are depleted",  # Gemini 429
)


class ProviderError(RuntimeError):
    """AI 회사가 거절했거나 닿지 않는다. message는 그대로 화면에 보여도 된다 (키는 가렸다).

    code는 회사가 거절한 까닭에 붙인 이름이다 (없으면 None). 글은 바뀔 수 있어, 까닭을 가릴 때는 code와 status를 먼저 본다."""

    def __init__(self, label: str, status: int | None, message: str, code: str | None = None):
        super().__init__(f"{label}: {message}" + (f" (HTTP {status})" if status else ""))
        self.provider = label.lower()  # registry.ProviderId와 같은 이름
        self.status, self.message, self.code = status, message, code

    @property
    def reason(self) -> Reason | None:
        """사람이 할 일이 갈리는 까닭: 키를 고친다 · 돈을 채운다 · 한도를 본다 · 기다린다. 요청 쪽 문제면 None."""
        if self.status in (401, 403) or self.code == "API_KEY_INVALID":
            return "key_refused"
        if self.status == 402 or self.code in NO_CREDIT_CODES or any(w in self.message.lower() for w in NO_CREDIT_WORDS):
            return "no_credit"
        if self.status == 429:
            return "rate_limited"
        if self.status is None or self.status == 408 or self.status >= 500:
            return "unreachable"
        return None


def connect(read_seconds: float) -> httpx.Client:
    """오래 쓰는 연결 묶음. 회사가 달라도 함께 쓸 수 있다 (연결은 주소마다 따로 둔다)."""
    return httpx.Client(timeout=httpx.Timeout(read_seconds, connect=5.0), limits=KEEP)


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
    attempts: int = ATTEMPTS,
    timeout: float | None = None,
) -> dict:
    """JSON 하나를 주고받는다. 붐비거나(429) 잠깐 아픈 서버(5xx)는 쉬었다 다시, 나머지는 ProviderError.
    잔액이 없다는 429는 다시 보내도 같으므로 바로 알린다.

    attempts: 모두 몇 번 보내나. 기다릴 틈이 없는 일(검색 중의 재정렬)은 1을 준다.
    timeout: 이 요청만 기다리는 시간(초). 없으면 연결의 것을 쓴다.
    refused: 거절 응답으로 만든 오류를 회사마다 더 좁은 오류로 바꾼다 (예: 입력이 너무 길다는 거절).
    """
    wait = httpx.USE_CLIENT_DEFAULT if timeout is None else timeout
    for attempt in range(attempts):
        last = attempt == attempts - 1
        try:
            r = client.request(method, url, headers=headers, json=json, params=params, timeout=wait)
        except httpx.TimeoutException:
            raise ProviderError(label, None, "응답이 너무 늦습니다") from None  # 이미 돈이 나갔을 수 있어 다시 보내지 않는다
        except httpx.TransportError:
            if last:
                raise ProviderError(label, None, "연결할 수 없습니다") from None
            time.sleep(0.5 * 2**attempt)
            continue
        if r.is_error:
            error = ProviderError(label, r.status_code, *_refusal(r))
            if r.status_code in RETRY_STATUS and not last and error.reason != "no_credit":
                time.sleep(2**attempt)
                continue
            raise refused(error) if refused else error
        try:
            body = r.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise ProviderError(label, r.status_code, "답을 이해할 수 없습니다")
        return body
    raise AssertionError("unreachable")
