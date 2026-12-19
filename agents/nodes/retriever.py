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
from core.categories import CATEGORIES
from rag.search import get_searcher, saju_doc_ids

CATEGORY_WORDS = {key: label.replace("/", " ") for key, label, *_ in CATEGORIES}  # MONEY → "금전 재물"
GOD_GROUPS = {
    "비겁": ("비견", "겁재"),
    "식상": ("식신", "상관"),
    "재성": ("편재", "정재"),
    "관성": ("편관", "정관"),
    "인성": ("편인", "정인"),
}
HEAVY_GROUP_AT = 40.0  # 일간을 뺀 십성 비율에서 한 묶음이 이만큼이면 "많음"으로 검색어에 붙인다


def _rule_query(state: ConsultState, category: str) -> str:
    """검색어를 다시 쓰지 않았을 때(규칙 라우터 · LLM이 비움): 질문 + 카테고리 이름 + 사주에서 두드러진 십성 묶음.

    - "나는 어떤 사람이야?"처럼 일반 낱말만 있는 질문이 다른 카테고리 문서로 새지 않게 한다.
    - 재성이 많은 사주의 "돈 관리" 질문이 "재성이 많을 때" 구역도 찾게 한다. (2026-12-20)
    """
    parts = [state["user_message"], CATEGORY_WORDS.get(category, "")]
    saju = state.get("saju")
    gods = (saju.ten_gods if saju else None) or {}
    parts += [
        f"{g} 많음" for g, pair in GOD_GROUPS.items() if sum(gods.get(x, 0) for x in pair) >= HEAVY_GROUP_AT
    ]
    return " ".join(p for p in parts if p)


logger = logging.getLogger(__name__)

TOP_K = 5


def retriever(state: ConsultState) -> dict:
    emit_stage("retrieve")
    route = state.get("route")
    categories = (route.categories if route else None) or [state["session_category"]]
    # 검색어를 다시 쓴 게 없으면(규칙 라우터 · LLM이 비움) 상담 카테고리 이름을 붙인다.
    # "나는 어떤 사람이야?"처럼 일반 낱말만 있는 질문이 다른 카테고리 문서로 새지 않게 (2026-12-20)
    query = (route.search_query if route else None) or _rule_query(state, categories[0])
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
            # 궁합 문서는 함께 볼 사람이 있거나 개념 질문일 때만 (내 사주 질문에 "올해 두 사람에게"가 끼지 않게)
            compat_ok = bool(route and (route.about_partner or route.intent == "concept_question"))
            hits = searcher.search(
                query,
                categories=categories,
                saju_docs=saju_docs,
                k=TOP_K,
                vector=vectors[0],
                exclude_types=frozenset() if compat_ok else frozenset({"compat"}),
                pin_guide=True,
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
