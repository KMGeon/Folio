"""실행 묶음의 모양(설정 + DB + 바깥 모델). 만드는 일은 container.build가 한다."""

from __future__ import annotations

from dataclasses import dataclass

from folio_memory_server.config import Settings
from folio_memory_server.db.pool import Database
from folio_memory_server.providers.base import Embedder, Reranker
from folio_memory_server.providers.llm.base import LLM
from folio_memory_server.providers.missing import MissingEmbedder, MissingLLM


@dataclass
class App:
    settings: Settings
    db: Database
    embedder: Embedder
    reranker: Reranker
    llm: LLM
    ai_version: int = 0  # 이 모델들을 만든 설정 판. ai/runtime.py가 바뀌었는지 본다

    @property
    def can_embed(self) -> bool:
        return not isinstance(self.embedder, MissingEmbedder)

    @property
    def can_think(self) -> bool:
        return not isinstance(self.llm, MissingLLM)

    def close(self) -> None:
        self.db.close()
