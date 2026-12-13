"""③ Retriever (코드, LLM 없음) — M2 하이브리드 검색(BM25 + 벡터, RRF, 사주·카테고리 가산점)으로 근거를 찾는다.

- 검색어: Router의 `search_query`, 없으면 원래 질문.
- 가산점: Router 카테고리(없으면 세션 카테고리), 사주에 실제로 있는 십성·오행. 걸러 내지는 않는다.
- 실패하면 근거 없이 진행한다. Counselor가 "일반적인 해석"이라고 밝힌다 (agents.md 7장).
- 메모리 검색(mem_user, F5): 메모리를 켠 사용자만. `user_id`로 거르고(필수 인자), 사주에 기댄 기억은 지금 일간과
  같을 때만 쓴다. 검색어는 원래 질문이다 (Router 검색어는 명리 용어로 바뀌어 "직장인 3년차" 같은 사실과 멀다).
- 지식 검색어와 메모리 검색어를 **한 번에 임베딩**한다. 임베딩 API 왕복이 하나라 메모리를 붙여도 첫 문장이
  늦어지지 않는다 (설계의 asyncio.gather 대신, 2026-12-13).
- 메모리 검색이 실패해도 지식 근거는 그대로 쓴다.
"""

import logging

from django.conf import settings

from agents.nodes._stage import emit_stage
from agents.state import ConsultState, Evidence, MemorySnippet
from core import memory
from rag.search import get_searcher, saju_doc_ids

logger = logging.getLogger(__name__)

TOP_K = 5


def retriever(state: ConsultState) -> dict:
    emit_stage("retrieve")
    route = state.get("route")
    query = (route.search_query if route else None) or state["user_message"]
    categories = (route.categories if route else None) or [state["session_category"]]
    saju = state.get("saju")
    saju_docs = saju_doc_ids(saju.ten_gods, saju.elements) if saju else set()

    user_id = state.get("user_id")
    try:
        use_memory = bool(user_id) and memory.has_memories(user_id)
    except Exception:
        logger.exception("retriever: memory lookup failed")
        use_memory = False

    hits, memories = [], []
    try:
        searcher = get_searcher()
        texts = [query, state["user_message"]] if use_memory else [query]
        vectors = searcher.embedder.embed(texts) if searcher.chunks or use_memory else None
        if searcher.chunks:
            hits = searcher.search(
                query, categories=categories, saju_docs=saju_docs, k=TOP_K, vector=vectors[0]
            )
        if use_memory:
            memories = _memories(state, user_id, vectors[-1], searcher.embedder)
    except Exception:
        logger.exception("retriever: search failed")

    evidence = [
        Evidence(
            doc_id=h.doc_id,
            title=h.chunk.title,
            heading=h.chunk.heading,
            text=h.chunk.text,
            score=round(h.score, 5),
        )
        for h in hits
    ]
    return {"evidence": evidence, "memories": memories}


def _memories(state: ConsultState, user_id: int, vector, embedder) -> list[MemorySnippet]:
    saju = state.get("saju")
    route = state.get("route")
    k = settings.MEMORY_TOP_K + (2 if route and route.needs_memory else 0)  # "지난번에 말한…"이면 조금 더
    try:
        found = memory.search_memories(
            user_id=user_id,
            day_master=saju.day_master if saju else None,
            vector=vector,
            embedder=embedder,
            k=k,
        )
    except Exception:
        logger.exception("retriever: memory search failed")
        return []
    return [MemorySnippet(text=m.text, score=m.score) for m in found]
