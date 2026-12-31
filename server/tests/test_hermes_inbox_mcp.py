"""The small MCP server Hermes uses to answer letters and read the address book (integrations/hermes/folio_inbox_mcp.py)."""

import importlib.util
import io
import json
import urllib.error
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "integrations" / "hermes" / "folio_inbox_mcp.py"


@pytest.fixture
def mcp(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("folio_inbox_mcp", _PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.delenv("FOLIO_INBOX_TOKEN", raising=False)
    monkeypatch.delenv("FOLIO_BASE_URL", raising=False)
    monkeypatch.delenv("FOLIO_AGENT", raising=False)
    monkeypatch.setattr(module, "ENV_FILE", tmp_path / ".env")
    return module


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _call(mcp, arguments: dict, mid: int = 7) -> dict:
    return mcp.handle({"jsonrpc": "2.0", "id": mid, "method": "tools/call", "params": {"name": "inbox_send", "arguments": arguments}})


def test_handshake_and_tool_list(mcp):
    init = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
    assert init["result"]["protocolVersion"] == "2025-06-18"
    assert init["result"]["capabilities"] == {"tools": {}}
    assert mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    tools = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    assert [t["name"] for t in tools] == ["inbox_send", "inbox_agents"]
    assert tools[0]["inputSchema"]["required"] == ["to", "body"]


def test_unknown_method_and_tool(mcp):
    assert mcp.handle({"jsonrpc": "2.0", "id": 3, "method": "nope"})["error"]["code"] == -32601
    bad = mcp.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "rm", "arguments": {}}})
    assert bad["error"]["code"] == -32602


def test_missing_fields_and_missing_token(mcp):
    assert _call(mcp, {"to": "me"})["result"]["isError"] is True
    out = _call(mcp, {"to": "me", "body": "hi"})["result"]
    assert out["isError"] is True and "FOLIO_INBOX_TOKEN" in out["content"][0]["text"]


def test_sends_reply_with_token_from_env_file(mcp, monkeypatch):
    mcp.ENV_FILE.write_text("OTHER=1\nFOLIO_BASE_URL=https://folio.test/\nFOLIO_INBOX_TOKEN=folio_abc\n")
    seen = {}

    def fake_urlopen(req, timeout):
        seen["url"] = req.full_url
        seen["auth"] = req.get_header("Authorization")
        seen["body"] = json.loads(req.data)
        return _Resp(json.dumps({"id": 5, "from_agent": "home-server", "to_agent": "claude-code"}).encode())

    monkeypatch.setattr(mcp.urllib.request, "urlopen", fake_urlopen)
    out = _call(mcp, {"to": "claude-code", "body": "받았습니다", "reply_to": 4})["result"]
    assert out["isError"] is False
    assert "5번" in out["content"][0]["text"]
    assert seen["url"] == "https://folio.test/mcp/inbox"
    assert seen["auth"] == "Bearer folio_abc"
    assert seen["body"] == {"to": "claude-code", "body": "받았습니다", "payload": {"reply_to": 4}}
    assert "folio_abc" not in json.dumps(out)


@pytest.mark.parametrize("name", ["research-bot", None])
def test_both_tools_say_which_agent_they_are(mcp, monkeypatch, name):
    line = f"FOLIO_AGENT={name}\n" if name else ""
    mcp.ENV_FILE.write_text(f"FOLIO_BASE_URL=https://folio.test\nFOLIO_INBOX_TOKEN=folio_abc\n{line}")
    sent = []

    def fake_urlopen(req, timeout):
        sent.append((req.get_header("X-agent-id"), req.get_header("X-agent-tool")))
        return _Resp(json.dumps({"you": name, "rules": [], "agents": [], "id": 1, "from_agent": name, "to_agent": "x"}).encode())

    monkeypatch.setattr(mcp.urllib.request, "urlopen", fake_urlopen)
    assert mcp.send({"to": "x", "body": "hi"})[0] and mcp.agents({})[0]
    assert sent == [(name, "hermes")] * 2


def test_agent_name_that_cannot_be_a_header_is_explained(mcp, monkeypatch):
    mcp.ENV_FILE.write_text("FOLIO_BASE_URL=https://folio.test\nFOLIO_INBOX_TOKEN=folio_abc\nFOLIO_AGENT=조사봇\n")
    monkeypatch.setattr(mcp.urllib.request, "urlopen", lambda *a, **k: pytest.fail("a request went out"))
    ok, text = mcp.agents({})
    assert not ok and "FOLIO_AGENT" in text


def test_folio_error_is_reported_not_raised(mcp, monkeypatch):
    monkeypatch.setenv("FOLIO_BASE_URL", "https://folio.test")
    monkeypatch.setenv("FOLIO_INBOX_TOKEN", "folio_abc")

    def refuse(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b'{"detail": "\'x\' \xec\x97\x86\xec\x9d\x8c"}'))

    monkeypatch.setattr(mcp.urllib.request, "urlopen", refuse)
    out = _call(mcp, {"to": "x", "body": "hi"})["result"]
    assert out["isError"] is True
    assert "404" in out["content"][0]["text"]


def test_address_book_tool_returns_the_directory(mcp, monkeypatch):
    monkeypatch.setenv("FOLIO_BASE_URL", "https://folio.test")
    monkeypatch.setenv("FOLIO_INBOX_TOKEN", "folio_abc")
    seen = {}

    def fake_urlopen(req, timeout):
        seen["method"], seen["url"], seen["data"] = req.get_method(), req.full_url, req.data
        return _Resp(json.dumps({"you": "home-server", "rules": [], "agents": [{"name": "me"}]}).encode())

    monkeypatch.setattr(mcp.urllib.request, "urlopen", fake_urlopen)
    out = mcp.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "inbox_agents", "arguments": {}}})["result"]
    assert out["isError"] is False
    assert json.loads(out["content"][0]["text"])["you"] == "home-server"
    assert (seen["method"], seen["url"], seen["data"]) == ("GET", "https://folio.test/mcp/inbox/agents", None)


def test_without_an_address_nothing_is_sent(mcp, monkeypatch):
    """A default address would hand the token and the letter to someone else's server."""
    mcp.ENV_FILE.write_text("FOLIO_INBOX_TOKEN=folio_abc\n")
    monkeypatch.setattr(mcp.urllib.request, "urlopen", lambda *a, **k: pytest.fail("a request went out"))
    out = _call(mcp, {"to": "claude-code", "body": "hi"})["result"]
    assert out["isError"] is True and "FOLIO_BASE_URL" in out["content"][0]["text"]


@pytest.mark.parametrize(
    "args",
    [
        {"to": 42},
        {"to": "x" * 61},
        {"body": ["안녕"]},
        {"body": "  "},
        {"body": "가" * 16_001},
        {"reply_to": "번호"},
        {"reply_to": 0},
        {"reply_to": True},
        {"reply_to": 1.5},
        {"reply_to": None},
        {"payload": {"reply_to": 42}},
    ],
    ids=["name", "long-name", "body", "blank", "long-body", "string", "zero", "bool", "float", "null", "nested-reply"],
)
def test_invalid_letter_stays_local(mcp, monkeypatch, args):
    monkeypatch.setattr(mcp, "_request", lambda *a: pytest.fail("invalid letter sent"))
    out = _call(mcp, {"to": "codex", "body": "확인했습니다", **args})["result"]
    assert out["isError"] and out["content"][0]["text"]


def test_schema_and_valid_limits(mcp, monkeypatch):
    fields = mcp.SEND["inputSchema"]["properties"]
    assert fields["body"]["maxLength"] == 16_000 and fields["reply_to"]["minimum"] == 1
    assert mcp.AGENTS["annotations"]["readOnlyHint"] and not mcp.SEND["annotations"]["readOnlyHint"]

    def accept(method, path, data):
        assert data == {"to": "codex", "body": "가" * 16_000, "payload": {}}
        return True, {"id": 1, "from_agent": "home-server", "to_agent": "codex"}

    monkeypatch.setattr(mcp, "_request", accept)
    assert not _call(mcp, {"to": " codex ", "body": "가" * 16_000})["result"]["isError"]


def test_stdio_stays_available_after_bad_input_and_unexpected_responses(mcp, monkeypatch):
    monkeypatch.setenv("FOLIO_BASE_URL", "https://folio.example.com")
    monkeypatch.setenv("FOLIO_INBOX_TOKEN", "example-token")
    replies = iter([b"<html>", b"{}", b'{"you":"home-server","agents":[],"rules":[]}'])
    monkeypatch.setattr(mcp.urllib.request, "urlopen", lambda *a, **kw: _Resp(next(replies)))
    send = {"name": "inbox_send", "arguments": {"to": "codex", "body": "한글"}}
    params = [["invalid"], {"name": []}, {"name": "inbox_agents", "arguments": ["extra"]}, send, send, {"name": "inbox_agents"}]
    lines = [json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": p}) for i, p in enumerate(params)]
    stdout = io.StringIO()
    monkeypatch.setattr(mcp.sys, "stdin", io.StringIO("\n".join(lines)))
    monkeypatch.setattr(mcp.sys, "stdout", stdout)
    mcp.main()
    outputs = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert [out["id"] for out in outputs] == list(range(len(lines)))
    assert [out["error"]["code"] for out in outputs[:2]] == [-32602, -32602]
    assert [out["result"]["isError"] for out in outputs[2:]] == [True, True, True, False]
    assert "example-token" not in stdout.getvalue()
