"""테스트·e2e용 가짜 임베딩·리랭커 (결정적, 네트워크 없음)."""

from __future__ import annotations

import hashlib
import math
import re

from .base import DIM, Usage


def _bigrams(text: str) -> list[str]:
    t = re.sub(r"\s+", " ", text.lower()).strip()
    words = re.findall(r"\w+", t)
    grams = []
    for w in words:
        grams.append("w:" + w)
        for i in range(len(w) - 1):
            grams.append(w[i : i + 2])
    return grams or [t[:2]]


class FakeEmbedder:
    model = "fake-bigram-1024"

    def embed(self, texts: list[str], input_type: str):
        out = []
        for text in texts:
            v = [0.0] * DIM
            for g in _bigrams(text):
                h = int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "big")
                v[h % DIM] += 1.0 if (h >> 20) & 1 else -1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v])
        return out, Usage(
            "fake", self.model, "embed" if input_type == "document" else "recall_embed", input_tokens=sum(len(t) for t in texts) // 3
        )


class NoopReranker:
    def rerank(self, query: str, docs: list[str], top_k: int):
        return None, None
