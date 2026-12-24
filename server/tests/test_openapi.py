"""The OpenAPI document is the contract the web generates its API types from (DESIGN §5)."""

import json

from folio_server.cli import main
from folio_server.main import create_app, openapi_schema

# Every route the web reads an answer from, with the schema that answer must have.
WEB_ANSWERS = {
    ("/api/me", "get"): "Me",
    ("/api/auth/methods", "get"): "LoginMethods",
    ("/api/accounts", "post"): "AccountOut",
    ("/api/accounts/{account_id}/password", "put"): "AccountOut",
    ("/api/accounts/{account_id}/disabled", "patch"): "AccountOut",
    ("/api/tokens", "post"): "CreatedToken",
    ("/api/accounts/{account_id}/role", "patch"): "AccountOut",
    ("/api/jobs", "get"): "JobsOverview",
    ("/api/jobs/timeline", "get"): "JobTimeline",
    ("/api/inbox/agents", "get"): "AgentsOverview",
    ("/api/inbox/messages", "get"): "MessagesPage",
    ("/api/inbox/messages/{message_id}/read", "post"): "MessageOut",
    ("/api/inbox/agents/{agent}/profile", "put"): "ProfileOut",
    ("/api/inbox/webhooks/{agent}", "put"): "WebhookCreated",
    ("/api/inbox/webhooks/{agent}/test", "post"): "WebhookTestResult",
    ("/api/library/counts", "get"): "LibraryCounts",
    ("/api/library/{doc_id}", "get"): "LibraryDocOut",
    ("/api/library", "post"): "LibraryDocOut",
    ("/api/library/{doc_id}", "put"): "LibraryDocOut",
    ("/api/usage", "get"): "Usage",
}
WEB_LISTS = {
    ("/api/tokens", "get"): "TokenInfo",
    ("/api/accounts", "get"): "AccountOut",
    ("/api/library", "get"): "LibraryDocOut",
}


def _answer(doc: dict, path: str, method: str) -> dict:
    op = doc["paths"][path][method]
    ok = next(code for code in op["responses"] if code.startswith("2"))
    return op["responses"][ok]["content"]["application/json"]["schema"]


def test_every_web_answer_has_its_schema():
    doc = openapi_schema()
    for (path, method), name in WEB_ANSWERS.items():
        assert _answer(doc, path, method) == {"$ref": f"#/components/schemas/{name}"}, (path, method)
    for (path, method), name in WEB_LISTS.items():
        schema = _answer(doc, path, method)
        assert schema["type"] == "array" and schema["items"] == {"$ref": f"#/components/schemas/{name}"}, (path, method)


def test_a_job_has_no_enabled_flag_every_catalog_job_is_active():
    job = openapi_schema()["components"]["schemas"]["ScheduledJob"]
    assert "enabled" not in job["properties"]
    assert set(job["required"]) >= {"key", "name", "state", "runs", "next_run_at"}


def test_the_document_is_the_running_apps(settings):
    assert openapi_schema() == create_app(settings, run_scheduler=False).openapi()


def test_the_command_prints_it_as_sorted_json(capsys):
    assert main(["openapi"]) == 0
    printed = capsys.readouterr().out
    assert json.loads(printed) == openapi_schema()
    assert printed == json.dumps(openapi_schema(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
