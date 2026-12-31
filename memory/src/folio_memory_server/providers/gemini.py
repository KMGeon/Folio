"""Google Gemini: 정리(generateContent, JSON 스키마)와 임베딩."""

from __future__ import annotations

import math
import time

import httpx
from pydantic import BaseModel

from .base import DIM, InputTooLong, OutputTruncated, Usage
from .http import ProviderError, call
from .llm.prompting import PromptLLM, strict_schema

LABEL = "Gemini"
BASE = "https://generativelanguage.googleapis.com/v1beta"


def _auth(key: str) -> dict[str, str]:
    return {"x-goog-api-key": key}


def _refused(e: ProviderError) -> ProviderError:
    """거절 가운데 "입력이 너무 길다"를 가려낸다. 요청이 너무 크다는 HTTP 공통 답(413)만 알아본다.

    문서에는 입력 초과를 가리는 오류 코드나 글이 없다. 400은 까닭을 알 수 없어 그대로 둔다.
    """
    return InputTooLong(LABEL, e.status, e.message, e.code) if e.status == 413 else e


class GeminiLLM(PromptLLM):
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
            f"{BASE}/models/{model}:generateContent",
            headers=_auth(self._key),
            json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "responseJsonSchema": strict_schema(schema),
                    "maxOutputTokens": max_tokens,
                },
            },
            refused=_refused,
        )
        u = body.get("usageMetadata") or {}
        usage = Usage(
            "gemini",
            model,
            purpose,
            u.get("promptTokenCount", 0),
            u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0),  # 생각에 쓴 토큰도 돈이 나간다
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        cand = (body.get("candidates") or [{}])[0]
        reason = cand.get("finishReason") or (body.get("promptFeedback") or {}).get("blockReason")
        if reason == "MAX_TOKENS":
            raise OutputTruncated(purpose, usage)
        answer = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts") or [] if not p.get("thought"))
        if reason != "STOP" or not answer:
            raise RuntimeError(f"{purpose}: finishReason={reason}")
        return schema.model_validate_json(answer), usage


class GeminiEmbedder:
    BATCH = 100

    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None):
        self.name = model
        self.model = f"gemini/{model}"
        self._key = api_key
        self._http = client or httpx.Client(timeout=httpx.Timeout(20.0, connect=5.0))

    def _request(self, text: str, input_type: str) -> dict:
        config: dict = {"outputDimensionality": DIM}
        if self.name == "gemini-embedding-001":
            config["taskType"] = "RETRIEVAL_DOCUMENT" if input_type == "document" else "RETRIEVAL_QUERY"
        else:  # 2부터는 taskType 대신 글머리로 쓰임새를 알린다
            text = f"title: none | text: {text}" if input_type == "document" else f"task: search result | query: {text}"
        return {"model": f"models/{self.name}", "content": {"parts": [{"text": text}]}, "embedContentConfig": config}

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
                f"{BASE}/models/{self.name}:batchEmbedContents",
                headers=_auth(self._key),
                json={"requests": [self._request(t, input_type) for t in batch]},
            )
            vecs = [e.get("values") or [] for e in body.get("embeddings") or []]
            if len(vecs) != len(batch):
                raise ProviderError(LABEL, 200, "임베딩 개수가 보낸 글과 다릅니다")
            out.extend(_unit(v) for v in vecs)
            tokens += (body.get("usageMetadata") or {}).get("promptTokenCount", 0)
        purpose = "embed" if input_type == "document" else "recall_embed"
        return out, Usage("gemini", self.name, purpose, input_tokens=tokens, latency_ms=int((time.perf_counter() - started) * 1000))


def _unit(v: list[float]) -> list[float]:
    """줄인 차원의 001 벡터는 길이가 1이 아니다. 여러 조각의 평균을 낼 때 길이가 다르면 한쪽으로 쏠린다."""
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def models(api_key: str, client: httpx.Client) -> dict[str, list[str]]:
    llm: list[str] = []
    embed: list[str] = []
    params: dict = {"pageSize": 1000}
    while True:
        body = call(client, LABEL, "GET", f"{BASE}/models", headers=_auth(api_key), params=params)
        for m in body.get("models") or []:
            name, can = str(m.get("name", "")).removeprefix("models/"), m.get("supportedGenerationMethods") or []
            if "generateContent" in can and name.startswith("gemini") and not any(x in name for x in ("image", "tts", "audio", "live")):
                llm.append(name)
            if "embedContent" in can and name.startswith("gemini-embedding"):
                embed.append(name)
        if not body.get("nextPageToken"):
            break
        params["pageToken"] = body["nextPageToken"]
    return {"llm": sorted(llm, reverse=True), "embed": sorted(embed, reverse=True)}
