"""검색 후보: 뜻(벡터)과 낱말로 조각을 가져와 등수를 매긴다. 한 원본(페이지·노트)은 목록에서 자리를 하나만 쓴다.

조각마다 등수를 매기면, 노트가 많이 들어간 페이지 하나가 목록을 다 채워 질문에 맞는 다른 기억이 후보에도 들지 못한다.
그래서 조각을 넉넉히(FETCH) 가져온 뒤 결과가 될 원본을 기준으로 등수를 센다: 등수 = 앞에 나온 다른 원본의 수 + 1.
조각마다 원본이 다르면 조각 순서 그대로(1, 2, 3, …)다.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import NamedTuple

from sqlalchemy import ColumnElement, Integer, RowMapping, cast, desc, func, or_, select
from sqlalchemy.orm import Session

from folio_memory_server.db.models import Chunk

FETCH = 200  # 목록마다 가져오는 조각 수: 한 원본의 조각이 앞자리를 채워도 다른 원본이 들어올 만큼 넉넉히
CANDIDATES = 40  # 목록마다 남기는 서로 다른 원본 수

Source = tuple[str, int]  # 결과 하나가 되는 것: (종류, 번호)


class Placed(NamedTuple):
    """목록에 남긴 조각 하나."""

    row: RowMapping
    rank: int  # 앞에 나온 다른 원본의 수 + 1
    spot: int  # 남긴 조각 가운데 몇 번째인가: 등수가 같은 조각끼리는 앞선 것이 질문에 더 잘 맞은 것이다


def nearest(s: Session, vis: Sequence[ColumnElement[bool]], qvec: Sequence[float], model: str) -> list[RowMapping]:
    """질문과 뜻이 가까운 조각: 번호, 원본, 거리(d). 가까운 순서이고 거리가 같으면 조각 번호 순이다."""
    C = Chunk
    dist = C.embedding.cosine_distance(qvec)
    # 다른 모델의 벡터와는 거리를 잴 수 없다 (모델을 막 바꾼 뒤 옛 모델로 쓰인 조각이 잠깐 있을 수 있다)
    # 거리가 같은 조각은 번호 순: 순서도, FETCH개에서 끊길 때 무엇이 남는지도 실행마다 같아진다
    near = select(C.id, C.source_type, C.source_id, dist.label("d")).where(*vis, C.embed_model == model).order_by(dist, C.id).limit(FETCH)
    rows = s.execute(near).mappings().all()
    # HNSW 색인은 거리 순서가 조금 어긋난 채로 줄을 준다 (hnsw.iterative_scan = relaxed_order). 위의 ORDER BY는 색인이 준 순서를
    # 믿으므로 그것을 바로잡지 않는다. 등수를 매기기 전에 여기서 다시 줄을 세운다. 길이가 0인 벡터와의 거리(NaN)는 맨 뒤다
    return sorted(rows, key=lambda r: (math.isnan(r["d"]), 0.0 if math.isnan(r["d"]) else r["d"], r["id"]))


def worded(s: Session, vis: Sequence[ColumnElement[bool]], terms: Sequence[str], query: str) -> list[RowMapping]:
    """질문 낱말이 든 조각: 번호, 원본, 맞은 낱말 수(hits). 많이 맞은 순서, 같으면 글자가 닮은 순서, 그것도 같으면 조각 번호 순이다."""
    C = Chunk
    # 낱말은 소문자로 뽑았으니(_terms) 저장된 글도 소문자로 견준다. 그래야 대문자로 적힌 이름(오류 코드, 환경 변수)이 걸린다.
    # 색인 memory_chunks_lower_bigm 이 lower(text) 에 걸려 있다. 거르는 식이 색인의 식과 다르면 색인이 쓰이지 않는다
    low = func.lower(C.text)
    # 맞은 조각마다 소문자 글(low)을 한 번만 만든다. OFFSET 0 이 없으면 계획기가 이 하위 질의를 풀어, 아래의 low 자리마다
    # lower(text)를 다시 넣는다 (낱말 수 + 1번)
    matched = (
        select(C.id, C.source_type, C.source_id, low.label("low"))
        .where(*vis, or_(*[low.like(func.likequery(t)) for t in terms]))
        .offset(0)
        .subquery("matched")
    )
    found = [cast(matched.c.low.like(func.likequery(t)), Integer) for t in terms]
    hits = sum(found[1:], found[0])
    alike = func.bigm_similarity(matched.c.low, func.lower(query))
    best = select(matched.c.id, matched.c.source_type, matched.c.source_id, hits.label("hits"))
    return list(s.execute(best.order_by(desc("hits"), alike.desc(), matched.c.id).limit(FETCH)).mappings().all())


def place(rows: Sequence[RowMapping], sources: Mapping[int, frozenset[Source]], limit: int = CANDIDATES) -> list[Placed]:
    """잘 맞은 순서로 온 조각에 등수를 매기고, 서로 다른 원본이 limit개를 넘으려는 조각에서 멈춘다.

    원본이 없는 조각(보이지 않는 페이지에만 들어간 노트)은 건너뛴다: 결과가 되지 못하니 자리도 쓰지 않는다.
    """
    seen: set[Source] = set()
    out: list[Placed] = []
    for row in rows:
        mine = sources.get(row["id"])
        if not mine:
            continue
        if len(seen | mine) > limit:
            break
        out.append(Placed(row, len(seen - mine) + 1, len(out) + 1))
        seen |= mine
    return out
