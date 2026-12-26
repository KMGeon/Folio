"""성능 측정(scripts/bench.py)이 넣는 자료가, 재려는 길을 실제로 지나가는지 본다."""

import sys
from pathlib import Path

from folio_memory_server.search import service as search

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bench  # noqa: E402


def test_seeded_chunks_are_found_by_meaning(app, database_url):
    """조각은 재는 서버의 검색용 모델로 쓴 것으로 적혀야 한다. 이름이 다르면 뜻 후보 문장이 한 줄도 찾지 못해, /recall의 숫자에 뜻 검색이 빠진다."""
    seeded = bench.seed(database_url, "memory", 300, 7)
    with app.db.raw_tx() as conn:
        written_by = {r["embed_model"] for r in conn.execute("select distinct embed_model from memory_chunks").fetchall()}
    assert written_by == {app.embedder.model}
    question = " ".join(seeded["words"][:3])
    found = search.search(app, account=bench.ACCOUNT, profiles=["personal"], include_shared=True, query=question, top_k=10, trace=True)
    assert len(found["trace"]["vector"]) >= 40  # 뜻 후보가 다 찼다
    assert all(r["similarity"] is not None for r in found["results"])
