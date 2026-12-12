"""④s Smalltalk — 지금은 고정 답변. M3에서 소형 LLM 1~2문장으로 바꾼다."""

from agents.state import ConsultState

SMALLTALK_REPLY = "반가워요! 고민되는 일이 있으면 편하게 물어보세요. 사주를 근거로 함께 살펴볼게요."


def smalltalk(state: ConsultState) -> dict:
    return {"answer": SMALLTALK_REPLY, "answer_model": "rule"}
