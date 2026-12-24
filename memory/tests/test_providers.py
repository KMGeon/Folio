"""회사별 요청·답 모양. 네트워크 없이 httpx.MockTransport로 본다."""

import json

import httpx
import pytest

from folio_memory_server.providers import gemini, http, openai
from folio_memory_server.providers.base import DIM, OutputTruncated
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.providers.llm.prompting import strict_schema
from folio_memory_server.providers.llm.schemas import DreamOutput, Extraction, StandupOutput
from folio_memory_server.providers.voyage import VoyageEmbedder

LINES = [{"line_uuid": "u1", "role": "user", "text": "배포는 도커로"}]


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(http.time, "sleep", lambda _s: None)


def server(*answers):
    """준비한 답을 차례로 준다. 받은 요청은 seen에 남는다."""
    seen, queue = [], list(answers)

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        a = queue.pop(0)
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, httpx.Response) else httpx.Response(200, json=a)

    return httpx.Client(transport=httpx.MockTransport(handle)), seen


def _openai(text='{"notes": []}', status="completed", **over):
    content = [{"type": "output_text", "text": text}]
    out = [{"type": "reasoning", "summary": []}, {"type": "message", "content": content}]
    return {"status": status, "output": out, "usage": {"input_tokens": 11, "output_tokens": 7}, **over}


def _gemini(text='{"notes": []}', reason="STOP"):
    parts = [{"text": "생각", "thought": True}, {"text": text}]
    return {
        "candidates": [{"finishReason": reason, "content": {"parts": parts}}],
        "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 4, "thoughtsTokenCount": 3},
    }


@pytest.mark.parametrize("model", [Extraction, DreamOutput, StandupOutput])
def test_schema_follows_the_strict_rules(model):
    def walk(node, path="$"):
        if isinstance(node, list):
            for i, x in enumerate(node):
                walk(x, f"{path}[{i}]")
        if not isinstance(node, dict):
            return
        if "$ref" in node:
            assert set(node) == {"$ref"}, path
        if "properties" in node:
            assert node["required"] == list(node["properties"]) and node["additionalProperties"] is False, path
        if "enum" in node:
            assert node["type"] == "string", path
        assert not {"default", "minLength", "maxLength", "allOf"} & set(node), path
        for k, v in node.items():
            if k in ("properties", "$defs"):
                for name, x in v.items():
                    walk(x, f"{path}.{name}")
            else:
                walk(v, f"{path}.{k}")

    schema = strict_schema(model)
    walk(schema)
    assert schema["type"] == "object"


def test_schema_keeps_a_field_called_title():
    page = strict_schema(DreamOutput)["$defs"]["PageWrite"]["properties"]
    assert page["title"] == {"type": "string"} and "repo" in page


def test_openai_request_and_answer():
    client, seen = server(_openai('{"notes": [{"body": "배포는 도커", "line_uuids": ["u1"]}]}'))
    out, usage = openai.OpenAILLM("sk-key", "gpt-small", "gpt-big", client).extract(LINES, "demo", "2026-01-01")
    assert out.notes[0].body == "배포는 도커" and (usage.provider, usage.input_tokens, usage.output_tokens) == ("openai", 11, 7)
    body = json.loads(seen[0].content)
    assert seen[0].headers["authorization"] == "Bearer sk-key" and body["model"] == "gpt-small" and body["store"] is False
    assert body["text"]["format"]["strict"] is True and body["text"]["format"]["type"] == "json_schema"


def test_gemini_request_and_answer():
    client, seen = server(_gemini())
    out, usage = gemini.GeminiLLM("g-key", "gemini-a", "gemini-b", client).extract(LINES, None, "2026-01-01")
    assert out.notes == [] and usage.output_tokens == 7  # 생각 토큰까지
    assert seen[0].url.path == "/v1beta/models/gemini-a:generateContent" and seen[0].headers["x-goog-api-key"] == "g-key"
    assert "g-key" not in str(seen[0].url)
    assert json.loads(seen[0].content)["generationConfig"]["responseJsonSchema"]["type"] == "object"


@pytest.mark.parametrize(
    ("llm", "answer"),
    [
        (openai.OpenAILLM, _openai('{"notes": [', "incomplete", incomplete_details={"reason": "max_output_tokens"})),
        (gemini.GeminiLLM, _gemini('{"notes": [', "MAX_TOKENS")),
    ],
)
def test_a_cut_answer_is_told_apart(llm, answer):
    client, _ = server(answer)
    with pytest.raises(OutputTruncated) as e:
        llm("k", "m", "m", client).extract(LINES, None, "2026-01-01")
    assert e.value.usage.output_tokens == 7


@pytest.mark.parametrize(
    ("llm", "answer"),
    [
        (openai.OpenAILLM, {**_openai(), "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "no"}]}]}),
        (gemini.GeminiLLM, _gemini(reason="SAFETY")),
        (gemini.GeminiLLM, {"promptFeedback": {"blockReason": "SAFETY"}}),
    ],
)
def test_a_refusal_is_an_error(llm, answer):
    client, _ = server(answer)
    with pytest.raises(RuntimeError):
        llm("k", "m", "m", client).extract(LINES, None, "2026-01-01")


def test_openai_embeddings_come_back_in_order():
    data = [{"index": 1, "embedding": [0.0] * DIM}, {"index": 0, "embedding": [1.0] * DIM}]
    client, seen = server({"data": data, "usage": {"total_tokens": 5}})
    e = openai.OpenAIEmbedder("k", "text-embedding-3-small", client)
    vecs, usage = e.embed(["a", "b"], "document")
    assert vecs[0][0] == 1.0 and usage.input_tokens == 5 and e.model == "openai/text-embedding-3-small"
    assert json.loads(seen[0].content)["dimensions"] == DIM


@pytest.mark.parametrize(
    ("model", "text", "task"),
    [("gemini-embedding-001", "질문", "RETRIEVAL_QUERY"), ("gemini-embedding-2", "task: search result | query: 질문", None)],
)
def test_gemini_embeddings_say_what_the_text_is_for(model, text, task):
    client, seen = server({"embeddings": [{"values": [3.0, 4.0]}]})
    vecs, _ = gemini.GeminiEmbedder("k", model, client).embed(["질문"], "query")
    req = json.loads(seen[0].content)["requests"][0]
    assert req["content"]["parts"][0]["text"] == text and req["embedContentConfig"].get("taskType") == task
    assert req["embedContentConfig"]["outputDimensionality"] == DIM and vecs == [[0.6, 0.8]]


def test_missing_vectors_are_not_stored_against_the_wrong_text():
    client, _ = server({"data": [{"index": 0, "embedding": [1.0]}]})
    with pytest.raises(ProviderError):
        openai.OpenAIEmbedder("k", "m", client).embed(["a", "b"], "document")


def test_busy_server_is_tried_again_and_a_bad_key_is_not():
    ok = {"data": [{"index": 0, "embedding": [1.0]}]}
    client, seen = server(httpx.Response(429, json={}), httpx.ConnectError("x"), ok)
    assert VoyageEmbedder("k", "voyage-4-lite", client).embed(["a"], "query")[0] == [[1.0]]
    assert len(seen) == 3
    leaked = "sk-" + "a" * 30
    client, seen = server(httpx.Response(401, json={"error": {"message": f"Incorrect API key provided: {leaked}"}}))
    with pytest.raises(ProviderError) as e:
        openai.OpenAIEmbedder("k", "m", client).embed(["a"], "query")
    assert len(seen) == 1 and leaked not in str(e.value) and "401" in str(e.value)


def test_a_slow_answer_is_not_asked_twice():
    client, seen = server(httpx.ReadTimeout("x"))
    with pytest.raises(ProviderError):
        openai.OpenAILLM("k", "m", "m", client).extract(LINES, None, "2026-01-01")
    assert len(seen) == 1


def test_model_lists_keep_only_what_folio_can_use():
    names = ["gpt-5-mini", "gpt-audio", "gpt-image-1", "text-embedding-3-small", "text-embedding-ada-002", "whisper-1", "o3"]
    client, _ = server({"data": [{"id": n} for n in names]})
    assert openai.models("k", client) == {"llm": ["o3", "gpt-5-mini"], "embed": ["text-embedding-3-small"]}
    pages = [
        {"models": [{"name": "models/gemini-x", "supportedGenerationMethods": ["generateContent"]}], "nextPageToken": "n"},
        {
            "models": [
                {"name": "models/gemini-embedding-2", "supportedGenerationMethods": ["embedContent"]},
                {"name": "models/gemini-x-image", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemma-3", "supportedGenerationMethods": ["generateContent"]},
            ]
        },
    ]
    client, seen = server(*pages)
    assert gemini.models("k", client) == {"llm": ["gemini-x"], "embed": ["gemini-embedding-2"]}
    assert seen[1].url.params["pageToken"] == "n"
