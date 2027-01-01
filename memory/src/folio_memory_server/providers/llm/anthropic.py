"""Anthropic 구조화 출력(json_schema)으로 추출·드림."""

from __future__ import annotations

import time
from collections.abc import Sequence

import anthropic
from anthropic.types import CacheControlEphemeralParam, TextBlockParam
from pydantic import BaseModel

from ..base import InputTooLong, OutputTruncated, Usage
from ..http import ProviderError
from .prompting import PromptLLM

# 캐시 자리. 그 자리까지의 글이 지난 요청과 글자까지 같으면 회사가 그 부분을 캐시에서 읽는다 (값은 prices.py).
# 1시간 둔다: 드림은 절반이 1분 안에 이어 돌지만 나머지는 5분을 넘겨 온다 (30분 안 73%, 1시간 안 90%. docs/PERFORMANCE.md)
CACHED: CacheControlEphemeralParam = {"type": "ephemeral", "ttl": "1h"}
CACHE_MARKS = 4  # 한 요청에 둘 수 있는 캐시 자리


class AnthropicLLM(PromptLLM):
    def __init__(self, api_key: str, extract_model: str, dream_model: str):
        super().__init__(extract_model, dream_model)
        self.client = anthropic.Anthropic(api_key=api_key, max_retries=3, timeout=300)

    def _parse[T: BaseModel](self, model: str, system: str, user: str, schema: type[T], purpose: str, max_tokens: int):
        return self._send(model, system, user, schema, purpose, max_tokens)

    def _parse_after[T: BaseModel](
        self, model: str, system: str, front: Sequence[str], user: str, schema: type[T], purpose: str, max_tokens: int
    ):
        """지시문 끝과 앞부분의 마지막 세 덩어리 끝에 캐시 자리를 둔다 (바뀌는 곳이 뒤쪽이다). 그 앞의 덩어리는 자리 없이 그대로 보낸다."""
        plain = max(0, len(front) - (CACHE_MARKS - 1))
        blocks: list[TextBlockParam] = [
            {"type": "text", "text": text} if i < plain else {"type": "text", "text": text, "cache_control": CACHED}
            for i, text in enumerate(front)
        ]
        marked: list[TextBlockParam] = [{"type": "text", "text": system, "cache_control": CACHED}]
        return self._send(model, marked, [*blocks, {"type": "text", "text": user}], schema, purpose, max_tokens)

    def _send[T: BaseModel](
        self,
        model: str,
        system: str | list[TextBlockParam],
        user: str | list[TextBlockParam],
        schema: type[T],
        purpose: str,
        max_tokens: int,
    ) -> tuple[T, Usage]:
        started = time.perf_counter()
        # messages.parse는 잘린 답을 stop_reason을 보기 전에 형식 오류로 던진다 → 직접 부르고 끝난 까닭부터 본다
        try:
            resp = self.client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)}},
            )
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
            raise failed(e) from None
        # 회사는 캐시에서 읽은 것과 캐시에 쓴 것을 input_tokens에서 빼고 따로 준다. 우리는 읽은 전체를 input_tokens로 적는다
        read, wrote = resp.usage.cache_read_input_tokens or 0, resp.usage.cache_creation_input_tokens or 0
        usage = Usage(
            "anthropic",
            model,
            purpose,
            resp.usage.input_tokens + read + wrote,
            resp.usage.output_tokens,
            latency_ms=int((time.perf_counter() - started) * 1000),
            cache_read_tokens=read,
            cache_write_tokens=wrote,
        )
        # model_context_window_exceeded: 입력과 답을 더한 것이 문맥 창을 채워 답이 끊겼다. 문서대로 잘린 답으로 다룬다
        if resp.stop_reason in ("max_tokens", "model_context_window_exceeded"):
            raise OutputTruncated(purpose, usage)
        answer = "".join(b.text for b in resp.content if b.type == "text")
        if resp.stop_reason == "refusal" or not answer:
            raise RuntimeError(f"{purpose}: stop_reason={resp.stop_reason}")
        return schema.model_validate_json(answer), usage


def ping(api_key: str, model: str) -> Usage:
    """몇 글자만 받는 가장 싼 요청. 답이 잘려도 회사가 답했다는 것은 안다."""
    started = time.perf_counter()
    try:
        with anthropic.Anthropic(api_key=api_key, timeout=20, max_retries=1) as client:
            resp = client.messages.create(model=model, max_tokens=16, messages=[{"role": "user", "content": "ok"}])
    except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
        raise failed(e) from None
    latency_ms = int((time.perf_counter() - started) * 1000)
    return Usage("anthropic", model, "check", resp.usage.input_tokens, resp.usage.output_tokens, latency_ms=latency_ms)


def failed(e: anthropic.APIStatusError | anthropic.APIConnectionError) -> ProviderError:
    """SDK의 오류를 우리 오류로."""
    if isinstance(e, anthropic.APIConnectionError):
        return ProviderError("Anthropic", None, "연결할 수 없습니다")
    message, code = _refusal(e)
    kind = InputTooLong if _too_long(e.status_code, message) else ProviderError
    return kind("Anthropic", e.status_code, message, code)


def _too_long(status: int, reason: str) -> bool:
    """입력이 한도를 넘어 거절됐는가. 413은 요청 바이트 한도, 400의 "prompt is too long"은 입력만으로 문맥 창을 넘은 것이다.

    이 400에는 오류 코드가 없어 문서에 적힌 글로 가린다. 글이 바뀌면 지금까지처럼 ProviderError가 된다.
    """
    return status == 413 or (status == 400 and "prompt is too long" in reason.lower())


def _refusal(e: anthropic.APIStatusError) -> tuple[str, str | None]:
    """(보여 줄 글, 오류 코드). 코드는 지출 한도처럼 몇 가지 거절에만 온다."""
    body = e.body if isinstance(e.body, dict) else {}
    err = body.get("error")
    err = err if isinstance(err, dict) else {}
    details = err.get("details")
    code = details.get("error_code") if isinstance(details, dict) else None
    return str(err.get("message") or "요청이 거절되었습니다")[:500], code if isinstance(code, str) else None
