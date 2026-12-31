"""SDK 예제: 저장 → 검색 → 페이지 보기.

    folio-memory login --server http://localhost:8080   # 처음 한 번. 주소와 키를 설정 파일에 적는다
    python examples/python_sdk.py
"""
from folio_memory import MemoryClient

mem = MemoryClient()
print(mem.remember("shop 배포는 금요일에 하지 않는다 (2026-12-20 기준)", repo="shop"))
for hit in mem.recall("shop 배포 언제 하면 안 돼?", repo="shop"):
    print(f"{hit.score:.2f} [{hit.source} · {hit.age_days}일 전] {hit.text[:80]}")
    for line in hit.evidence_lines("  "):  # 페이지 글에서 빠진 숫자와 날짜는 근거 노트에 있다
        print(line)
for page in mem.pages(repo="shop"):
    print(page["type"], page["slug"], f"v{page['version']}")
