import json

from folio_memory_server.ingest.importer import import_mem0


def test_import_mem0(app, tmp_path):
    p = tmp_path / "m.jsonl"
    rows = [
        {
            "id": f"id{i}",
            "user_id": "mugeon-hermes",
            "memory": f"기억 {i} 내용",
            "created_at": "2026-11-01T00:00:00+00:00",
            "metadata": {"domain": "company" if i % 2 else "life", "repo": "acme-admin"},
        }
        for i in range(5)
    ]
    p.write_text("SET\n" + "\n".join(json.dumps(r, ensure_ascii=False) for r in rows))
    assert import_mem0(app, str(p), "acct", "domain", batch=2) == {"read": 5, "imported": 5}
    assert import_mem0(app, str(p), "acct", "domain", batch=2) == {"read": 5, "imported": 0}
    with app.db.raw_tx() as conn:
        profs = {r["profile"]: r["n"] for r in conn.execute("select profile, count(*) as n from memory_episodes group by 1").fetchall()}
        assert profs == {"work": 2, "personal": 3}
        assert conn.execute("select count(*) as n from memory_chunks").fetchone()["n"] == 5
