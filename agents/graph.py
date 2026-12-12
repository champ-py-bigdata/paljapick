"""대화 그래프 조립 (docs/agents.md 2장).

START → router ─┬─ saju_question/followup → saju_analyst → retriever → counselor → verifier → END
                ├─ concept_question ───────────────→ retriever ↗           (실패 시 counselor 재작성 1회)
                ├─ smalltalk → smalltalk → END
                └─ out_of_scope / risk_flags → guardrail → END
"""

from __future__ import annotations

from functools import lru_cache

from langgraph.graph import END, START, StateGraph

from agents.nodes.counselor import counselor
from agents.nodes.guardrail import guardrail
from agents.nodes.retriever import retriever
from agents.nodes.router import next_after_router, router
from agents.nodes.saju_analyst import saju_analyst
from agents.nodes.smalltalk import smalltalk
from agents.nodes.verifier import mark_rewrite, next_after_verifier, verifier
from agents.state import ChatMessage, ConsultState


def build_graph():
    g = StateGraph(ConsultState)
    g.add_node("router", router)
    g.add_node("saju_analyst", saju_analyst)
    g.add_node("retriever", retriever)
    g.add_node("counselor", counselor)
    g.add_node("verifier", verifier)
    g.add_node("mark_rewrite", mark_rewrite)
    g.add_node("smalltalk", smalltalk)
    g.add_node("guardrail", guardrail)

    g.add_edge(START, "router")
    g.add_conditional_edges(
        "router",
        next_after_router,
        ["saju_analyst", "retriever", "smalltalk", "guardrail"],
    )
    g.add_edge("saju_analyst", "retriever")
    g.add_edge("retriever", "counselor")
    g.add_edge("counselor", "verifier")
    g.add_conditional_edges("verifier", next_after_verifier, {"rewrite": "mark_rewrite", "end": END})
    g.add_edge("mark_rewrite", "counselor")
    g.add_edge("smalltalk", END)
    g.add_edge("guardrail", END)
    return g.compile()


@lru_cache(maxsize=1)
def get_graph():
    return build_graph()


def initial_state(
    *,
    session_id: str,
    user_id: int,
    reading_id: int | None,
    session_category: str,
    user_message: str,
    history: list[ChatMessage],
    streaming: bool = False,
) -> ConsultState:
    return {
        "session_id": session_id,
        "user_id": user_id,
        "reading_id": reading_id,
        "session_category": session_category,
        "user_message": user_message,
        "history": history,
        "streaming": streaming,
        "route": None,
        "saju": None,
        "luck": None,
        "caveats": [],
        "evidence": [],
        "memories": [],
        "answer": None,
        "answer_model": None,
        "suggestions": [],
        "fixes": [],
        "verdict": None,
        "rewrites": 0,
    }


def run_consult(state: ConsultState) -> ConsultState:
    """비스트리밍 경로 (기존 /messages). 최종 상태를 돌려준다."""
    return get_graph().invoke(state)


def mermaid() -> str:
    """문서·발표용 그래프 그림 (Mermaid)."""
    return get_graph().get_graph().draw_mermaid()
