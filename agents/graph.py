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
from llm.gateway import message_budget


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
        "llm_usage": None,
    }


def run_consult(state: ConsultState) -> ConsultState:
    """비스트리밍 경로 (기존 /messages). 최종 상태를 돌려준다.

    메시지 하나를 LLM 예산(호출 4회·20초, agents.md 7장) 안에서 처리하고, 호출 기록을 `llm_usage`에 담는다.
    """
    with message_budget() as budget:
        try:
            result = get_graph().invoke(state)
        except Exception as exc:
            # 실패해도 이미 부른 LLM 호출은 비용·하루 상한에 들어가야 하므로 사용량을 예외에 붙여 보낸다
            exc.llm_usage = budget.usage()  # type: ignore[attr-defined]
            raise
    return {**result, "llm_usage": budget.usage()}


def mermaid() -> str:
    """문서·발표용 그래프 그림 (Mermaid)."""
    return get_graph().get_graph().draw_mermaid()


def trace_of(result: ConsultState) -> dict:
    """답변 메시지에 저장하는 실행 기록 (F9 피드백·평가셋 후보용). 개인 정보(이름·생년월일)는 넣지 않는다."""
    route = result.get("route")
    luck = result.get("luck")
    verdict = result.get("verdict")
    return {
        "route": route.model_dump(mode="json") if route else None,
        "luck": luck.model_dump(exclude_none=True) if luck else None,
        "caveats": list(result.get("caveats") or []),
        "evidence": [
            {"doc_id": e.doc_id, "heading": e.heading, "score": e.score} for e in result.get("evidence") or []
        ],
        "rewrites": result.get("rewrites", 0),
        "verdict_reasons": list(verdict.reasons) if verdict else [],
        "fixes": [f.model_dump() for f in result.get("fixes") or []],
        "model": result.get("answer_model"),
        "llm": result.get("llm_usage"),
    }
