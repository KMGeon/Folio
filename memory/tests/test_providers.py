"""회사별 요청·답 모양. 네트워크 없이 httpx.MockTransport로 본다."""

import json

import anthropic
import httpx
import httpx2
import pytest

from folio_memory_server.providers import gemini, http, openai
from folio_memory_server.providers.base import DIM, InputTooLong, OutputTruncated
from folio_memory_server.providers.http import ProviderError
from folio_memory_server.providers.llm.anthropic import AnthropicLLM
from folio_memory_server.providers.llm.prompting import PromptLLM, strict_schema
from folio_memory_server.providers.llm.schemas import DreamOutput, Extraction, ProfileSeed, StandupOutput
from folio_memory_server.providers.registry import PROVIDERS
from folio_memory_server.providers.voyage import VoyageEmbedder, VoyageReranker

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


@pytest.mark.parametrize("model", [Extraction, DreamOutput, ProfileSeed, StandupOutput])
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


def refused(company, status, body):
    """회사가 status·body로 거절했을 때 추출이 내는 오류와, 그동안 보낸 요청 수. body가 글이면 JSON이 아닌 답이다."""
    how = {"json": body} if isinstance(body, dict) else {"text": body}
    if company == "anthropic":  # 이 SDK는 httpx2를 쓴다
        seen = []

        def handle(request):
            seen.append(request)
            return httpx2.Response(status, **how)

        llm = AnthropicLLM("k", "m", "m")
        llm.client = anthropic.Anthropic(api_key="k", http_client=httpx2.Client(transport=httpx2.MockTransport(handle)))
    else:
        client, seen = server(httpx.Response(status, **how))
        llm = {"openai": openai.OpenAILLM, "gemini": gemini.GeminiLLM}[company]("k", "m", "m", client)
    with pytest.raises(ProviderError) as e:
        llm.extract(LINES, None, "2026-01-01")
    return e.value, len(seen)


@pytest.mark.parametrize(
    ("company", "status", "body"),
    [
        (
            "anthropic",
            400,
            {
                "type": "error",
                "error": {"type": "invalid_request_error", "message": "prompt is too long: 1200000 tokens > 1000000 maximum"},
            },
        ),
        ("anthropic", 413, "Request Entity Too Large"),
        (
            "openai",
            400,
            {
                "error": {
                    "message": "Your input exceeds the context window of this model.",
                    "type": "invalid_request_error",
                    "param": "input",
                    "code": "context_length_exceeded",
                }
            },
        ),
        ("openai", 413, "Request Entity Too Large"),
        ("gemini", 413, "Request Entity Too Large"),
    ],
)
def test_an_input_too_long_for_the_model_is_told_apart(company, status, body):
    error, asked = refused(company, status, body)
    assert type(error) is InputTooLong and error.status == status
    assert asked == 1  # 같은 크기로 다시 보내지 않는다. 줄여서 다시 보내는 것은 부르는 쪽의 일이다


@pytest.mark.parametrize(
    ("company", "body"),
    [
        ("anthropic", {"type": "error", "error": {"type": "invalid_request_error", "message": "max_tokens: Field required"}}),
        (
            "openai",
            {
                "error": {
                    "message": "The requested model 'nope' does not exist.",
                    "type": "invalid_request_error",
                    "param": "model",
                    "code": "model_not_found",
                }
            },
        ),
        ("gemini", {"error": {"code": 400, "message": "Invalid JSON payload received.", "status": "INVALID_ARGUMENT"}}),
    ],
)
def test_other_bad_requests_stay_plain_errors(company, body):
    error, _ = refused(company, 400, body)
    assert type(error) is ProviderError and error.status == 400


def _claude(answer: str, usage: dict):
    """답 하나를 주는 Anthropic. 받은 요청의 본문은 seen에 남는다."""
    seen = []

    def handle(request):
        seen.append(json.loads(request.content))
        message = {"id": "msg_1", "type": "message", "role": "assistant", "model": "m", "stop_reason": "end_turn", "stop_sequence": None}
        return httpx2.Response(200, json={**message, "content": [{"type": "text", "text": answer}], "usage": usage})

    llm = AnthropicLLM("k", "m", "m")
    # 제한 시간은 진짜와 같이 준다: 없으면 SDK가 출력 한도가 큰 요청(드림)을 보내기 전에 막는다
    llm.client = anthropic.Anthropic(api_key="k", timeout=300, http_client=httpx2.Client(transport=httpx2.MockTransport(handle)))
    return llm, seen


def test_claude_dream_marks_the_front_for_the_cache_and_counts_what_was_cached():
    """드림 요청은 지시문 끝과 페이지 목록의 마지막 세 덩어리 끝에 1시간 캐시 자리를 둔다 (한 요청에 넷까지).

    그 앞의 덩어리와 호출마다 달라지는 뒷부분에는 두지 않는다.

    회사는 캐시에서 읽은 것과 캐시에 쓴 것을 input_tokens에서 빼고 주므로, 더해서 읽은 전체를 적는다."""
    answer = DreamOutput(writes=[], already_known=[], kept=[], held=[], cards=[], summary="").model_dump_json()
    used = {"input_tokens": 700, "cache_read_input_tokens": 40_000, "cache_creation_input_tokens": 2_000, "output_tokens": 30}
    llm, seen = _claude(answer, used)
    pages = [
        {"type": "work", "slug": f"p{i}", "version": 1, "title": "t", "summary": "s", "current": "c", "full": i == 0} for i in range(220)
    ]
    _, usage = llm.dream("personal", [], pages, "2027-01-01")
    (body,) = seen
    hour = {"type": "ephemeral", "ttl": "1h"}
    assert [b.get("cache_control") for b in body["system"]] == [hour]
    *front, rest = body["messages"][0]["content"]
    assert [b.get("cache_control") for b in front] == [None, None, hour, hour, hour] and "cache_control" not in rest
    assert "".join(b["text"] for b in front).count("### work/") == 220 and rest["text"].startswith("오늘: 2027-01-01")
    assert (usage.input_tokens, usage.cache_read_tokens, usage.cache_write_tokens) == (42_700, 40_000, 2_000)


def test_claude_requests_without_a_front_stay_one_plain_text():
    llm, seen = _claude('{"notes": []}', {"input_tokens": 900, "output_tokens": 5})
    _, usage = llm.extract(LINES, None, "2026-01-01")
    (body,) = seen
    assert isinstance(body["system"], str) and isinstance(body["messages"][0]["content"], str)
    assert (usage.input_tokens, usage.cache_read_tokens, usage.cache_write_tokens) == (900, 0, 0)


class Seen(PromptLLM):
    """모델을 부르지 않고, 보낼 글만 잡아 둔다."""

    def _parse(self, model, system, user, schema, purpose, max_tokens):
        self.user = user
        return schema(notes=[]), None


def test_a_long_line_is_read_to_its_end():
    """SDK는 줄을 8,000자까지 저장한다. 7,000자 줄의 끝에 적힌 결론도 모델에 간다."""
    llm = Seen("m", "m")
    llm.extract([{"line_uuid": "u1", "role": "assistant", "text": "가" * 7000 + " 결론: 포트는 8080"}], None, "2026-01-01")
    assert llm.user.endswith("결론: 포트는 8080")
    llm.extract([{"line_uuid": "u1", "role": "assistant", "text": "가" * 8000 + "상한 밖"}], None, "2026-01-01")
    assert llm.user.endswith("가" * 8000)  # 다른 클라이언트가 보낸 더 긴 줄은 8,000자에서 자른다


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


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (httpx.Response(401, json={"error": {"message": "x"}}), "key_refused"),
        (httpx.Response(403, json={"error": {"message": "x"}}), "key_refused"),
        # Gemini는 틀린 키를 401이 아니라 400으로 거절하고, 까닭은 details에 적는다
        (httpx.Response(400, json={"error": {"code": 400, "message": "x", "details": [{"reason": "API_KEY_INVALID"}]}}), "key_refused"),
        (httpx.Response(400, json={"error": {"code": 400, "message": "x"}}), None),
        (httpx.Response(402, json={"error": {"message": "x"}}), "no_credit"),
        (httpx.Response(429, json={"error": {"message": "x", "code": "credit_balance_exhausted"}}), "no_credit"),
        (httpx.Response(429, json={"error": {"message": "x", "code": "insufficient_quota"}}), "no_credit"),
        # Gemini는 잔액이 없다는 것을 글로만 알린다
        (httpx.Response(429, json={"error": {"code": 429, "message": "Your prepayment credits are depleted. Please go"}}), "no_credit"),
        (httpx.Response(429, json={"error": {"message": "x", "code": "rate_limit_exceeded"}}), "rate_limited"),
        (httpx.Response(503, json={}), "unreachable"),
        (httpx.ConnectError("x"), "unreachable"),
        (httpx.ReadTimeout("x"), "unreachable"),
        (httpx.Response(200, text="이건 JSON이 아니다"), None),
        ({"data": []}, None),  # 답은 왔지만 쓸 수 없다
    ],
)
def test_a_refusal_says_what_kind_it_is(answer, reason):
    client, _ = server(answer, answer, answer)
    with pytest.raises(ProviderError) as e:
        openai.OpenAIEmbedder("k", "m", client).embed(["a"], "query")
    assert e.value.reason == reason


def _claude_says(message, **error):
    return {"type": "error", "error": {"type": "invalid_request_error", "message": message, **error}}


@pytest.mark.parametrize(
    ("status", "body", "reason"),
    [
        (400, _claude_says("Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing"), "no_credit"),
        (400, _claude_says("You have reached your specified API usage limits. You will regain access on"), "no_credit"),
        (400, _claude_says("You have reached your specified workspace API usage limits. You will regain access on"), "no_credit"),
        (429, _claude_says("x", details={"error_code": "enforced_spend_limit_reached"}), "no_credit"),
        (402, _claude_says("x"), "no_credit"),
        (429, _claude_says("x"), "rate_limited"),
        (401, _claude_says("invalid x-api-key"), "key_refused"),
        (400, _claude_says("max_tokens: Field required"), None),
    ],
)
def test_claude_without_credit_is_told_apart_from_a_wrong_request(status, body, reason):
    error, _ = refused("anthropic", status, body)
    assert error.reason == reason


def test_no_credit_is_not_asked_again():
    client, seen = server(httpx.Response(429, json={"error": {"message": "x", "code": "credit_balance_exhausted"}}))
    with pytest.raises(ProviderError):
        VoyageEmbedder("k", "voyage-4-lite", client).embed(["a"], "query")
    assert len(seen) == 1


@pytest.mark.parametrize("pid", list(PROVIDERS))
def test_every_company_has_a_cheap_request_that_names_it(pid, monkeypatch):
    """점검은 회사 이름으로 상태를 적는다. 거절한 오류와 답한 사용량이 같은 이름을 대야 한다."""
    real, claude = httpx.Client, anthropic.Anthropic

    def answering(status, body):
        def made(library, client):
            return client(transport=library.MockTransport(lambda _: library.Response(status, json=body)))

        monkeypatch.setattr(httpx, "Client", lambda **_: made(httpx, real))
        monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: claude(**kw, http_client=made(httpx2, httpx2.Client)))

    vec = [1.0] * DIM
    answering(
        200,
        {
            "data": [{"index": 0, "embedding": vec}],
            "embeddings": [{"values": vec}],
            **{"id": "m", "type": "message", "role": "assistant", "model": "m", "content": [], "stop_reason": "max_tokens"},
            "usage": {"input_tokens": 1, "output_tokens": 1, "total_tokens": 1},
        },
    )
    usage = PROVIDERS[pid].ping("k")
    assert (usage.provider, usage.purpose) == (pid, "check")
    answering(401, {"error": {"message": "x"}})
    with pytest.raises(ProviderError) as e:
        PROVIDERS[pid].ping("k")
    assert (e.value.provider, e.value.reason) == (pid, "key_refused")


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


def test_reranker_asks_once_and_says_why_it_failed():
    good = {"data": [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.2}], "usage": {"total_tokens": 7}}
    client, seen = server(
        good,
        httpx.Response(401, json={"detail": "bad key"}),
        httpx.Response(503, json={}),
        httpx.ReadTimeout("slow"),
        {"detail": "no data"},
        {"data": [{"index": None}]},
    )
    r = VoyageReranker("k", "rank", 1.0, client)
    order, usage = r.rerank("q", ["a", "b"], 2)
    assert order == [(1, 0.9), (0, 0.2)] and usage.input_tokens == 7
    for reason in ("key_refused", "unreachable", "unreachable", "unreachable", "unreachable"):
        with pytest.raises(ProviderError) as e:
            r.rerank("q", ["a", "b"], 2)
        assert e.value.reason == reason
    assert len(seen) == 6  # 실패해도 다시 보내지 않는다
