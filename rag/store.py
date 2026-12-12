"""벡터 저장소 (design.md 5.3). 검색 코드는 이 얇은 인터페이스만 본다.

- `PgVectorStore`: PostgreSQL + pgvector. 운영과 docker compose 기본값.
- `MemoryStore`: 넘파이 행렬. 테스트·평가·SQLite 로컬 개발에서 쓴다.

청크가 수백 개라 인덱스(HNSW) 없이 정확 검색으로 충분하다. 수천 개를 넘기면 그때 인덱스를 단다.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np


class VectorStore(Protocol):
    def search(self, vector: np.ndarray, k: int) -> list[tuple[str, float]]:
        """(청크 키, 코사인 유사도)를 유사도가 높은 순서로 k개."""
        ...


class MemoryStore:
    def __init__(self, keys: list[str], vectors: np.ndarray):
        if len(keys) != len(vectors):
            raise ValueError("청크 키와 벡터 개수가 다르다")
        self.keys = list(keys)
        self.vectors = np.asarray(vectors, dtype=np.float32)

    def search(self, vector: np.ndarray, k: int) -> list[tuple[str, float]]:
        if not self.keys:
            return []
        sims = self.vectors @ np.asarray(vector, dtype=np.float32)
        top = np.argsort(-sims)[:k]
        return [(self.keys[i], float(sims[i])) for i in top]


class PgVectorStore:
    """`rag.models.KnowledgeChunk`의 embedding 열을 pgvector 코사인 거리로 찾는다."""

    def __init__(self, embedder_name: str):
        self.embedder_name = embedder_name

    def search(self, vector: np.ndarray, k: int) -> list[tuple[str, float]]:
        from pgvector.django import CosineDistance

        from rag.models import KnowledgeChunk

        rows = (
            KnowledgeChunk.objects.filter(embedder=self.embedder_name)
            .annotate(distance=CosineDistance("embedding", list(map(float, vector))))
            .order_by("distance")
            .values_list("key", "distance")[:k]
        )
        return [(key, 1.0 - float(dist)) for key, dist in rows]
