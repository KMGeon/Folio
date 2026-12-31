"""Anthropic 구조화 출력(json_schema)으로 추출·드림."""

from __future__ import annotations

import time

import anthropic
from pydantic import BaseModel

from ..base import InputTooLong, OutputTruncated, Usage
from ..http import ProviderError
from .prompting import PromptLLM


class AnthropicLLM(PromptLLM):
    def __init__(self, api_key: str, extract_model: str, dream_model: str):
        super().__init__(extract_model, dream_model)
        self.client = anthropic.Anthropic(api_key=api_key, max_retries=3, timeout=300)

    def _parse[T: BaseModel](self, model: str, system: str, user: str, schema: type[T], purpose: str, max_tokens: int):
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
        usage = Usage(
            "anthropic",
            model,
            purpose,
            resp.usage.input_tokens,
            resp.usage.output_tokens,
            latency_ms=int((time.perf_counter() - started) * 1000),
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
