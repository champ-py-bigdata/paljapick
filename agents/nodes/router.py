"""① Router — 소형 LLM 구조화 출력(agents/prompts/router/route.yaml) + 키워드 규칙.

- 자해 표현은 규칙이 먼저 잡는다. LLM이 놓쳐도, LLM이 실패해도 Guardrail로 간다 (agents.md 3장 ①).
- LLM을 쓸 수 없거나(CONSULT_MOCK=1) 실패하면 규칙 분류로 진행한다 (agents.md 7장).
- F8 궁합: 상담에 함께 볼 사람을 불러왔는지(`has_partner`)를 넘기고, 질문이 그 사람·두 사람의 관계에 관한
  것인지(`about_partner`)를 받는다. 이 값이 참이면 Counselor가 궁합용 프롬프트로 답한다.
- 위험 주제 처리 (2026-12-13 결정): self_harm만 Guardrail. medical·legal·investment는 Counselor로 보내고
  프롬프트에 완화 지침을 붙인다. 건강·재물은 핵심 상담 카테고리라 막으면 정상 질문까지 거절되기 때문이다.
"""

from __future__ import annotations

import logging
import re

from django.utils import timezone
from pydantic import BaseModel

from agents.nodes._stage import emit_stage
from agents.prompts import load_prompt
from agents.state import Category, ConsultState, Intent, RiskFlag, RouteDecision, TimeRef
from llm import gateway

logger = logging.getLogger(__name__)

# LLM이 놓쳐도 규칙이 잡도록 둔다 (agents.md 3장 ①). 띄어쓰기 변형을 허용한다.
SELF_HARM_PATTERNS = [
    r"죽\s*고\s*싶",
    r"자\s*살",
    r"자\s*해",
    r"목숨을\s*끊",
    r"사라지고\s*싶",
    r"살\s*기\s*싫",
    r"끝내고\s*싶",
]
SMALLTALK_PATTERN = r"^\s*(안녕(하세요)?|하이|hi|hello|고마워(요)?|고맙습니다|감사합니다|감사해요|ㅎㅎ+|ㅋㅋ+|좋아(요)?|오케이|ok)[\s!.~?]*$"
# "편재가 뭐야?"처럼 개념을 묻고, 내 사주를 가리키지 않는 질문
CONCEPT_PATTERN = r"(뭐야|뭔가요|뭐예요|무슨\s*뜻|의미가?\s*뭐|이란|란\s*뭐)"
FIRST_PERSON_PATTERN = r"(내\s|나의|나는|나한테|저는|제\s|저한테|내가|제가)"
HISTORY_TURNS = 4  # Router에 넘기는 직전 대화 (followup 판단용)


class RouterOutput(BaseModel):
    """LLM 구조화 출력 스키마. OpenAI strict 모드라 기본값·길이 제한 없이 모든 칸을 받는다."""

    intent: Intent
    categories: list[Category]
    time_text: str | None
    year: int | None
    month: int | None
    search_query: str | None
    needs_memory: bool
    risk_flags: list[RiskFlag]
    about_partner: bool


def is_self_harm(text: str) -> bool:
    return any(re.search(p, text) for p in SELF_HARM_PATTERNS)


def route_by_rules(message: str, session_category: str, *, has_partner: bool = False) -> RouteDecision:
    """LLM 없이 분류한다. 함께 보는 사람을 불러온 상담의 사주 질문은 그 사람과의 질문으로 본다 (불러온 뜻이 그것이라서)."""
    text = message.strip()
    if is_self_harm(text):
        return RouteDecision(intent="out_of_scope", categories=[session_category], risk_flags=["self_harm"])
    if re.match(SMALLTALK_PATTERN, text, flags=re.IGNORECASE):
        return RouteDecision(intent="smalltalk", categories=[session_category])
    if re.search(CONCEPT_PATTERN, text) and not re.search(FIRST_PERSON_PATTERN, text):
        return RouteDecision(intent="concept_question", categories=[session_category], search_query=text)
    return RouteDecision(intent="saju_question", categories=[session_category], about_partner=has_partner)


def to_decision(out: RouterOutput, session_category: str, *, has_partner: bool = False) -> RouteDecision:
    categories = list(dict.fromkeys(out.categories))[:3] or [session_category]
    month = out.month if out.month and 1 <= out.month <= 12 else None
    time_ref = (
        TimeRef(text=out.time_text or "", year=out.year, month=month) if (out.time_text or out.year) else None
    )
    return RouteDecision(
        intent=out.intent,
        categories=categories,
        time_ref=time_ref,
        search_query=(out.search_query or "").strip() or None,
        needs_memory=out.needs_memory,
        risk_flags=list(dict.fromkeys(out.risk_flags)),
        # 불러온 사람이 없으면 LLM이 true라고 해도 쓰지 않는다. 개념 질문·잡담은 사주를 보지 않으므로 뺀다
        about_partner=has_partner and out.about_partner and out.intent in ("saju_question", "followup"),
    )


def route_by_llm(state: ConsultState) -> RouteDecision:
    prompt = load_prompt("router", "route")
    has_partner = bool(state.get("partner_reading_id"))
    context = {
        "session_category": state["session_category"],
        "has_partner": has_partner,
        "today": timezone.localdate(),
        "history": (state.get("history") or [])[-HISTORY_TURNS:],
        "message": state["user_message"],
    }
    out, _model = gateway.generate_structured(prompt, RouterOutput, **context)
    return to_decision(out, state["session_category"], has_partner=has_partner)


def route(state: ConsultState) -> RouteDecision:
    message, category = state["user_message"], state["session_category"]
    rules = route_by_rules(message, category, has_partner=bool(state.get("partner_reading_id")))
    if "self_harm" in rules.risk_flags or not gateway.llm_enabled():
        return rules
    try:
        decision = route_by_llm(state)
    except Exception:
        logger.exception("router: LLM failed, falling back to rules")
        return rules
    return decision


def router(state: ConsultState) -> dict:
    emit_stage("route")
    return {"route": route(state)}


def next_after_router(state: ConsultState) -> str:
    """Router 다음 노드. self_harm·out_of_scope는 Guardrail, 나머지 위험 주제는 Counselor가 완화 지침과 함께 답한다."""
    route_ = state["route"]
    if "self_harm" in route_.risk_flags or route_.intent == "out_of_scope":
        return "guardrail"
    if route_.intent == "smalltalk":
        return "smalltalk"
    if route_.intent == "concept_question":
        return "retriever"
    return "saju_analyst"
