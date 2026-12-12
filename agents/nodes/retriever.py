"""③ Retriever (코드, LLM 없음) — M2 하이브리드 검색(BM25 + 벡터, RRF, 사주·카테고리 가산점)으로 근거를 찾는다.

- 검색어: Router의 `search_query`, 없으면 원래 질문.
- 가산점: Router 카테고리(없으면 세션 카테고리), 사주에 실제로 있는 십성·오행. 걸러 내지는 않는다.
- 실패하면 근거 없이 진행한다. Counselor가 "일반적인 해석"이라고 밝힌다 (agents.md 7장).
- 메모리 검색(mem_user)은 M4에서 붙인다.
"""

import logging

from agents.nodes._stage import emit_stage
from agents.state import ConsultState, Evidence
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

    try:
        hits = get_searcher().search(query, categories=categories, saju_docs=saju_docs, k=TOP_K)
    except Exception:
        logger.exception("retriever: search failed")
        hits = []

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
    return {"evidence": evidence, "memories": []}
