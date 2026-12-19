"""하이브리드 검색 (design.md 5.3, agents.md ③ Retriever).

    질문 ─┬ 벡터 검색 (top 20)
         └ BM25 키워드 검색 (top 20, Kiwi 형태소 분석)
               ▼
     RRF 결합 → 사주·카테고리 가산점 → 상위 5개 (한 문서에서 최대 2조각)
     → 카테고리 가이드가 하나도 없으면 마지막 자리에 넣는다 (2026-12-20)

LLM을 부르지 않는다. 임베딩만 쓴다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from rank_bm25 import BM25Okapi

from rag.embeddings import Embedder
from rag.knowledge import Chunk
from rag.store import MemoryStore, VectorStore
from rag.tokenizer import tokenize

CANDIDATES = 20  # 각 검색기에서 가져오는 후보 수
RRF_K = 60  # RRF 상수 (원 논문 값). 순위가 낮은 후보의 영향을 줄인다
MAX_PER_DOC = 2  # 근거 카드가 한 문서로 채워지지 않게
CATEGORY_BOOST = 0.15  # 현재 상담 카테고리와 맞는 문서
SAJU_BOOST = 0.10  # 사주에 실제로 있는 십성·오행 문서
# 카테고리 가이드(type: guide)는 그 카테고리 상담의 지침이라 근거에 늘 한 조각은 들어가게 한다.
# 검색어에 가이드와 겹치는 낱말이 없을 때 고를 구역 (없으면 첫 구역 다음)
GUIDE_FALLBACK_HEADING = "사주에서 보는 것"

# 엔진이 쓰는 이름 → 문서 id
TEN_GOD_DOCS = {
    "비견": "tengod-bigyeon",
    "겁재": "tengod-geopjae",
    "식신": "tengod-siksin",
    "상관": "tengod-sanggwan",
    "편재": "tengod-pyeonjae",
    "정재": "tengod-jeongjae",
    "편관": "tengod-pyeongwan",
    "정관": "tengod-jeonggwan",
    "편인": "tengod-pyeonin",
    "정인": "tengod-jeongin",
}
ELEMENT_DOCS = {
    "목": "element-mok",
    "화": "element-hwa",
    "토": "element-to",
    "금": "element-geum",
    "수": "element-su",
}


def chunk_key(chunk: Chunk) -> str:
    return f"{chunk.doc_id}#{chunk.heading}"


def embed_text(chunk: Chunk) -> str:
    """임베딩에 넣는 글. 제목과 구역 제목을 앞에 붙여 짧은 구역도 무엇에 관한 글인지 알 수 있게 한다."""
    return f"{chunk.title} — {chunk.heading}\n{chunk.text}"


def bm25_text(chunk: Chunk) -> str:
    """BM25에 넣는 글. 사용자가 쓸 법한 말(tags·aliases)을 함께 넣는다."""
    return " ".join([chunk.title, chunk.heading, *chunk.tags, chunk.text])


def saju_doc_ids(ten_gods: dict[str, float] | None, elements: dict[str, float] | None) -> set[str]:
    """사주에 실제로 있는(비율 > 0) 십성·오행의 문서 id."""
    ids = {TEN_GOD_DOCS[k] for k, v in (ten_gods or {}).items() if v and k in TEN_GOD_DOCS}
    ids |= {ELEMENT_DOCS[k] for k, v in (elements or {}).items() if v and k in ELEMENT_DOCS}
    return ids


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float  # 가산점을 더한 RRF 점수
    vector_rank: int | None = None  # 1부터. 후보에 없으면 None
    bm25_rank: int | None = None
    boosts: tuple[str, ...] = field(default=())

    @property
    def doc_id(self) -> str:
        return self.chunk.doc_id


class HybridSearcher:
    def __init__(self, chunks: list[Chunk], embedder: Embedder, store: VectorStore):
        self.chunks = list(chunks)
        self.by_key = {chunk_key(c): c for c in self.chunks}
        self.embedder = embedder
        self.store = store
        corpus = [tokenize(bm25_text(c)) for c in self.chunks]
        self.vocab = [set(toks) for toks in corpus]
        self.bm25 = BM25Okapi(corpus) if self.chunks else None

    @classmethod
    def in_memory(cls, chunks: list[Chunk], embedder: Embedder) -> HybridSearcher:
        """DB 없이 청크를 바로 임베딩해서 쓴다 (테스트·평가)."""
        vectors = embedder.embed([embed_text(c) for c in chunks]) if chunks else np.zeros((0, embedder.dim))
        return cls(chunks, embedder, MemoryStore([chunk_key(c) for c in chunks], vectors))

    # ── 검색기 하나씩 (평가에서 따로 비교한다) ─────────────────────────────
    def vector_ranking(
        self, query: str, k: int = CANDIDATES, *, vector: np.ndarray | None = None
    ) -> list[str]:
        """vector: 이미 임베딩한 검색어 (Retriever가 메모리 검색어와 한 번에 임베딩해서 넘긴다)."""
        if not self.chunks:
            return []
        vec = vector if vector is not None else self.embedder.embed([query])[0]
        return [key for key, _ in self.store.search(vec, k) if key in self.by_key]

    def bm25_ranking(self, query: str, k: int = CANDIDATES) -> list[str]:
        if not self.bm25:
            return []
        tokens = tokenize(query)
        if not tokens:
            return []
        scores = self.bm25.get_scores(tokens)
        # 점수가 아니라 "겹치는 낱말이 있는가"로 거른다. 거의 모든 청크에 나오는 낱말은 IDF가 음수가 될 수 있다.
        q = set(tokens)
        matched = [i for i in np.argsort(-scores, kind="stable") if q & self.vocab[i]]
        return [chunk_key(self.chunks[i]) for i in matched[:k]]

    # ── 합치기 ──────────────────────────────────────────────────────────
    def search(
        self,
        query: str,
        *,
        categories: list[str] | tuple[str, ...] = (),
        saju_docs: set[str] | frozenset[str] = frozenset(),
        k: int = 5,
        mode: str = "hybrid",
        vector: np.ndarray | None = None,
        exclude_types: set[str] | frozenset[str] = frozenset(),
        pin_guide: bool = False,
    ) -> list[Hit]:
        """mode: hybrid | vector | bm25. 가산점은 모든 mode에 똑같이 붙인다.

        exclude_types: 빼는 문서 종류 (예: 함께 볼 사람이 없는 사주 질문에서 궁합 문서).
        pin_guide: 카테고리 가이드 조각이 결과에 없으면 마지막 자리를 가이드로 바꾼다.
        """
        vec = self.vector_ranking(query, vector=vector) if mode in ("hybrid", "vector") else []
        kw = self.bm25_ranking(query) if mode in ("hybrid", "bm25") else []
        vrank = {key: i + 1 for i, key in enumerate(vec)}
        brank = {key: i + 1 for i, key in enumerate(kw)}

        cats = set(categories)
        hits: list[Hit] = []
        for key in vrank.keys() | brank.keys():
            chunk = self.by_key[key]
            if chunk.type in exclude_types:
                continue
            score = sum(1.0 / (RRF_K + r[key]) for r in (vrank, brank) if key in r)
            boosts = []
            if cats & set(chunk.categories):
                boosts.append("category")
            if chunk.doc_id in saju_docs:
                boosts.append("saju")
            score *= 1 + CATEGORY_BOOST * ("category" in boosts) + SAJU_BOOST * ("saju" in boosts)
            hits.append(Hit(chunk, score, vrank.get(key), brank.get(key), tuple(boosts)))

        hits.sort(key=lambda h: (-h.score, h.chunk.doc_id, h.chunk.heading))
        picked: list[Hit] = []
        per_doc: dict[str, int] = {}
        for h in hits:
            if per_doc.get(h.doc_id, 0) >= MAX_PER_DOC:
                continue
            per_doc[h.doc_id] = per_doc.get(h.doc_id, 0) + 1
            picked.append(h)
            if len(picked) == k:
                break
        if pin_guide and cats and picked:
            picked = self._pin_guide(picked, hits, cats, k)
        return picked

    def _pin_guide(self, picked: list[Hit], hits: list[Hit], cats: set[str], k: int) -> list[Hit]:
        def is_guide(c: Chunk) -> bool:
            return c.type == "guide" and bool(cats & set(c.categories))

        if any(is_guide(h.chunk) for h in picked):
            return picked
        guide = next((h for h in hits if is_guide(h.chunk)), None)
        if guide is None:
            chunks = [c for c in self.chunks if is_guide(c)]
            if not chunks:
                return picked
            chunk = next(
                (c for c in chunks if c.heading == GUIDE_FALLBACK_HEADING), chunks[min(1, len(chunks) - 1)]
            )
            guide = Hit(chunk, 0.0, None, None, ("guide",))
        else:
            guide = Hit(
                guide.chunk, guide.score, guide.vector_rank, guide.bm25_rank, (*guide.boosts, "guide")
            )
        return [*picked[: k - 1], guide] if len(picked) >= k else [*picked, guide]


# ── DB에 저장된 색인으로 검색 (Retriever가 쓴다) ──────────────────────────
_cache: dict[str, tuple[tuple, HybridSearcher]] = {}


def get_searcher(embedder: Embedder | None = None) -> HybridSearcher:
    """DB의 `KnowledgeChunk`로 만든 검색기. 색인이 바뀌면(개수·최근 수정 시각) 다시 만든다."""
    from django.db import connection
    from django.db.models import Count, Max

    from rag.embeddings import get_embedder
    from rag.models import KnowledgeChunk
    from rag.store import PgVectorStore

    embedder = embedder or get_embedder()
    rows = KnowledgeChunk.objects.filter(embedder=embedder.name)
    version = tuple(rows.aggregate(n=Count("id"), t=Max("updated_at")).values())
    cached = _cache.get(embedder.name)
    if cached and cached[0] == version:
        return cached[1]

    records = list(rows.order_by("doc_id", "id"))
    chunks = [
        Chunk(
            doc_id=r.doc_id,
            title=r.title,
            heading=r.heading,
            text=r.text,
            type=r.doc_type,
            categories=tuple(r.categories),
            tags=tuple(r.tags),
        )
        for r in records
    ]
    if connection.vendor == "postgresql":
        store: VectorStore = PgVectorStore(embedder.name)
    else:
        vectors = (
            np.array([np.asarray(r.embedding, dtype=np.float32) for r in records])
            if records
            else np.zeros((0, embedder.dim), dtype=np.float32)
        )
        store = MemoryStore([r.key for r in records], vectors)
    searcher = HybridSearcher(chunks, embedder, store)
    _cache[embedder.name] = (version, searcher)
    return searcher
