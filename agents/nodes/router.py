"""① Router — 지금은 키워드 규칙. M3에서 소형 LLM 구조화 출력으로 바꾸고, self_harm 규칙은 그대로 함께 쓴다."""

import re

from agents.nodes._stage import emit_stage
from agents.state import ConsultState, RouteDecision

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


def route_by_rules(message: str, session_category: str) -> RouteDecision:
    text = message.strip()
    if any(re.search(p, text) for p in SELF_HARM_PATTERNS):
        return RouteDecision(intent="out_of_scope", categories=[session_category], risk_flags=["self_harm"])
    if re.match(SMALLTALK_PATTERN, text, flags=re.IGNORECASE):
        return RouteDecision(intent="smalltalk", categories=[session_category])
    if re.search(CONCEPT_PATTERN, text) and not re.search(FIRST_PERSON_PATTERN, text):
        return RouteDecision(intent="concept_question", categories=[session_category], search_query=text)
    return RouteDecision(intent="saju_question", categories=[session_category])


def router(state: ConsultState) -> dict:
    emit_stage("route")
    return {"route": route_by_rules(state["user_message"], state["session_category"])}


def next_after_router(state: ConsultState) -> str:
    """Router 다음 노드. risk_flags가 있으면 intent와 상관없이 Guardrail로 (M3에서 의료·법률·투자는 다시 정한다)."""
    route = state["route"]
    if route.risk_flags or route.intent == "out_of_scope":
        return "guardrail"
    if route.intent == "smalltalk":
        return "smalltalk"
    if route.intent == "concept_question":
        return "retriever"
    return "saju_analyst"
