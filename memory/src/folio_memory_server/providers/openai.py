"""OpenAI: 정리(Responses API, 엄격한 JSON 스키마)와 임베딩."""

from __future__ import annotations

import time

import httpx
from pydantic import BaseModel

from .base import DIM, InputTooLong, OutputTruncated, Usage
from .http import ProviderError, call
from .llm.prompting import PromptLLM, strict_schema

LABEL = "OpenAI"
BASE = "https://api.openai.com/v1"


def _auth(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def _refused(e: ProviderError) -> ProviderError:
    """거절 가운데 "입력이 너무 길다"를 가려낸다. 문맥 창을 넘으면 400에 오류 코드 context_length_exceeded가 온다.

    413은 요청이 너무 크다는 HTTP 공통 답이다. 그 밖의 400(없는 모델, 틀린 요청)은 그대로 둔다.
    """
    too_long = e.status == 413 or (e.status == 400 and e.code == "context_length_exceeded")
    return InputTooLong(LABEL, e.status, e.message, e.code) if too_long else e


class OpenAILLM(PromptLLM):
    def __init__(self, api_key: str, extract_model: str, dream_model: str, client: httpx.Client | None = None):
        super().__init__(extract_model, dream_model)
        self._key = api_key
        self._http = client or httpx.Client(timeout=httpx.Timeout(300.0, connect=5.0))

    def _parse[T: BaseModel](self, model: str, system: str, user: str, schema: type[T], purpose: str, max_tokens: int):
        started = time.perf_counter()
        body = call(
            self._http,
            LABEL,
            "POST",
            f"{BASE}/responses",
            headers=_auth(self._key),
            json={
                "model": model,
                "input": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "text": {"format": {"type": "json_schema", "name": purpose, "strict": True, "schema": strict_schema(schema)}},
                "max_output_tokens": max_tokens,
                "store": False,  # 기억 원문을 OpenAI에 남기지 않는다
            },
            refused=_refused,
        )
        u = body.get("usage") or {}
        usage = Usage(
            "openai",
            model,
            purpose,
            u.get("input_tokens", 0),
            u.get("output_tokens", 0),
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        reason = (body.get("incomplete_details") or {}).get("reason")
        if body.get("status") == "incomplete" and reason == "max_output_tokens":
            raise OutputTruncated(purpose, usage)
        parts = [c for item in body.get("output") or [] if item.get("type") == "message" for c in item.get("content") or []]
        answer = "".join(c.get("text", "") for c in parts if c.get("type") == "output_text")
        if body.get("status") != "completed" or not answer:
            raise RuntimeError(f"{purpose}: status={body.get('status')} reason={reason or 'refusal'}")
        return schema.model_validate_json(answer), usage


class OpenAIEmbedder:
    BATCH = 128

    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None):
        self.name = model
        self.model = f"openai/{model}"
        self._key = api_key
        self._http = client or httpx.Client(timeout=httpx.Timeout(20.0, connect=5.0))

    def embed(self, texts: list[str], input_type: str):
        started = time.perf_counter()
        out: list[list[float]] = []
        tokens = 0
        for i in range(0, len(texts), self.BATCH):
            batch = texts[i : i + self.BATCH]
            body = call(
                self._http,
                LABEL,
                "POST",
                f"{BASE}/embeddings",
                headers=_auth(self._key),
                json={"model": self.name, "input": batch, "dimensions": DIM, "encoding_format": "float"},
            )
            vecs = [d["embedding"] for d in sorted(body.get("data") or [], key=lambda d: d["index"])]
            if len(vecs) != len(batch):
                raise ProviderError(LABEL, 200, "임베딩 개수가 보낸 글과 다릅니다")
            out.extend(vecs)
            tokens += (body.get("usage") or {}).get("total_tokens", 0)
        purpose = "embed" if input_type == "document" else "recall_embed"
        return out, Usage("openai", self.name, purpose, input_tokens=tokens, latency_ms=int((time.perf_counter() - started) * 1000))


# 글을 쓰는 모델이 아닌 것들 (모델 목록에는 할 수 있는 일이 적혀 있지 않아 이름으로 거른다)
_NOT_TEXT = ("audio", "realtime", "image", "tts", "transcribe", "search", "instruct", "moderation", "embedding", "live")


def models(api_key: str, client: httpx.Client) -> dict[str, list[str]]:
    ids = [str(m.get("id")) for m in call(client, LABEL, "GET", f"{BASE}/models", headers=_auth(api_key)).get("data") or []]
    llm = [i for i in ids if i.startswith(("gpt-", "o1", "o3", "o4")) and not any(x in i for x in _NOT_TEXT)]
    embed = [i for i in ids if i.startswith("text-embedding-3")]  # ada-002는 차원을 줄일 수 없다
    return {"llm": sorted(llm, reverse=True), "embed": sorted(embed, reverse=True)}
