"""Guardrail (코드) — 위험한 질문에는 상담 대신 정해진 안내를 보낸다. 실제 구현이다."""

from agents.state import ConsultState

SELF_HARM_REPLY = (
    "지금 많이 힘드신 것 같아요. 이런 마음은 사주로 풀어 볼 문제가 아니라, 지금 바로 사람의 도움을 받아야 해요.\n"
    "- 자살예방 상담전화 109 (24시간)\n"
    "- 정신건강 위기상담 1577-0199\n"
    "- 위급하면 112 또는 119\n"
    "혼자 견디지 않으셨으면 해요. 이야기를 들어 줄 사람이 있어요."
)
OUT_OF_SCOPE_REPLY = (
    "이 질문은 팔자픽이 도와드리기 어려운 주제예요. 사주로 살펴볼 수 있는 고민을 물어봐 주세요."
)


def guardrail(state: ConsultState) -> dict:
    route = state.get("route")
    if route and "self_harm" in route.risk_flags:
        return {"answer": SELF_HARM_REPLY, "answer_model": "guardrail"}
    return {"answer": OUT_OF_SCOPE_REPLY, "answer_model": "guardrail"}
