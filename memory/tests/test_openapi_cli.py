"""`folio-memory-server openapi`: the document the web generates its memory types from."""

import json

from folio_memory_server.cli import main
from folio_memory_server.main import create_app


def test_openapi_prints_the_apps_document_without_settings(capsys, monkeypatch):
    monkeypatch.delenv("MEMORY_DATABASE_URL", raising=False)
    assert main(["openapi"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc == create_app().openapi()
    assert "/api/memory/recall" in doc["paths"]
