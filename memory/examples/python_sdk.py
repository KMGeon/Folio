"""SDK 예제: 저장 → 검색 → 페이지 보기.

    export FOLIO_MEMORY_URL=http://127.0.0.1:8890   # 키는 folio-memory login 또는 FOLIO_MEMORY_API_KEY
    python examples/python_sdk.py
"""
from folio_memory import MemoryClient

mem = MemoryClient()
print(mem.remember("folio 배포는 오라클에서 docker compose로 한다 (2026-12-20 기준)", repo="folio-ai"))
for hit in mem.recall("folio 배포 방법", repo="folio-ai"):
    print(f"{hit.score:.2f} [{hit.source} · {hit.age_days}일 전] {hit.text[:80]}")
    for line in hit.evidence_lines("  "):  # 페이지 글에서 빠진 숫자와 날짜는 근거 노트에 있다
        print(line)
for page in mem.pages(repo="folio-ai"):
    print(page["type"], page["slug"], f"v{page['version']}")
