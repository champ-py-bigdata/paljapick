"""대화 그래프 조립 (docs/agents.md 2장).

START → router ─┬─ saju_question/followup → saju_analyst → retriever → counselor → verifier → END
                ├─ concept_question ───────────────→ retriever ↗           (실패 시 counselor 재작성 1회)
                ├─ smalltalk → smalltalk → END
                └─ out_of_scope / risk_flags → guardrail → END
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache, wraps

from django.db import connections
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

_caller_thread: ContextVar[int | None] = ContextVar("graph_caller_thread", default=None)


@contextmanager
def _caller_scope() -> Iterator[None]:
    token = _caller_thread.set(threading.get_ident())
    try:
        yield
    finally:
        _caller_thread.reset(token)


def _closes_db(node):
    """노드가 그래프를 부른 스레드가 아닌 곳에서 돌았다면, 끝날 때 그 스레드의 DB 연결을 닫는다.

    `stream(stream_mode="custom")`은 실행마다 새 스레드에서 노드를 돌린다 (`invoke`는 부른 스레드에서 돈다).
    Django는 요청 스레드의 연결만 요청이 끝날 때 정리하므로, 노드 스레드(SajuAnalyst·Retriever의 ORM)에서 연 연결은
    스레드가 끝난 뒤에도 닫히지 않고 남는다 (`conn_max_age=60`이라 "오래된 연결 닫기"로도 닫히지 않는다).
    트랜잭션 안의 연결은 닫지 않는다 — 닫으면 그 트랜잭션이 깨진다."""

    @wraps(node)
    def run(state):
        try:
            return node(state)
        finally:
            caller = _caller_thread.get()
            if caller is not None and caller != threading.get_ident():
                for conn in connections.all(initialized_only=True):
                    if not conn.in_atomic_block:
                        conn.close()

    return run


def build_graph():
    g = StateGraph(ConsultState)
    g.add_node("router", router)
    g.add_node("saju_analyst", _closes_db(saju_analyst))
    g.add_node("retriever", _closes_db(retriever))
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
    partner_reading_id: int | None = None,
) -> ConsultState:
    return {
        "session_id": session_id,
        "user_id": user_id,
        "reading_id": reading_id,
        "partner_reading_id": partner_reading_id,
        "session_category": session_category,
        "user_message": user_message,
        "history": history,
        "streaming": streaming,
        "route": None,
        "saju": None,
        "luck": None,
        "caveats": [],
        "partner": None,
        "partner_caveats": [],
        "compat": None,
        "evidence": [],
        "memories": [],
        "answer": None,
        "answer_model": None,
        "suggestions": [],
        "fixes": [],
        "verdict": None,
        "judge": None,
        "rewrites": 0,
        "llm_usage": None,
        "stream": None,
    }


def run_consult(state: ConsultState) -> ConsultState:
    """비스트리밍 경로 (기존 /messages). 최종 상태를 돌려준다.

    메시지 하나를 LLM 예산(호출 4회·20초, agents.md 7장) 안에서 처리하고, 호출 기록을 `llm_usage`에 담는다.
    """
    with message_budget() as budget, _caller_scope():
        try:
            result = get_graph().invoke(state)
        except Exception as exc:
            # 실패해도 이미 부른 LLM 호출은 비용·하루 상한에 들어가야 하므로 사용량을 예외에 붙여 보낸다
            exc.llm_usage = budget.usage()  # type: ignore[attr-defined]
            raise
    return {**result, "llm_usage": budget.usage()}


def stream_consult(state: ConsultState) -> Iterator[tuple[str, dict]]:
    """스트리밍 경로 (v2 SSE). 노드가 보낸 이벤트(`stage`·`sentence`·`fix`)를 ("event", 값)으로 하나씩 내주고,
    마지막에 ("result", 최종 상태)를 내준다. 예산·호출 기록은 `run_consult`와 같다.

    끝까지 읽어야 한다: 메시지 예산(ContextVar)을 이 제너레이터 안에서 열고 닫는다.
    """
    final: ConsultState | None = None
    with message_budget() as budget, _caller_scope():
        try:
            for mode, chunk in get_graph().stream(state, stream_mode=["custom", "values"]):
                if mode == "custom":
                    yield "event", chunk
                else:
                    final = chunk
        except Exception as exc:
            exc.llm_usage = budget.usage()  # type: ignore[attr-defined]
            raise
    assert final is not None
    yield "result", {**final, "llm_usage": budget.usage()}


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
        # F8: 함께 본 사람의 사주 번호만 (상대 삭제 때 이 상담을 함께 지우는 데도 쓴다). 이름·출생 정보는 남기지 않는다
        "partner": result["compat"].partner_reading_id if result.get("compat") else None,
        "evidence": [
            {"doc_id": e.doc_id, "heading": e.heading, "score": e.score} for e in result.get("evidence") or []
        ],
        "memories": len(result.get("memories") or []),  # 기억 내용은 남기지 않고 개수만 (F5)
        "rewrites": result.get("rewrites", 0),
        "verdict_reasons": list(verdict.reasons) if verdict else [],
        "judge": result.get("judge"),
        "fixes": [f.model_dump() for f in result.get("fixes") or []],
        "model": result.get("answer_model"),
        "llm": result.get("llm_usage"),
        "stream": result.get("stream"),
    }
