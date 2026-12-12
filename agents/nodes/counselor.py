"""④ Counselor — 지금은 기존 상담 프롬프트(build_prompt) + chat_complete를 그대로 부른다.

그래프 골격 단계에서도 서비스 동작이 바뀌지 않게 하려는 것이다. (CONSULT_MOCK=1이면 고정 답변)
M3 초에 카테고리별 YAML 프롬프트 + 문장 버퍼로 바꾼다 (agents.md 3장 ④, 6장).
"""

import logging

from agents.nodes._stage import emit_stage
from agents.state import ConsultState
from consult.services.llm_openai import chat_complete
from consult.services.prompts_consult import build_prompt

logger = logging.getLogger(__name__)

FALLBACK_REPLY = "지금은 답변을 만들 수 없어요. 잠시 후 다시 시도해 주세요."
NO_READING_REPLY = (
    "상담하려면 먼저 사주를 등록해 주세요. 내 사주 등록 화면에서 생년월일과 태어난 시간을 고르면 돼요."
)


def counselor(state: ConsultState) -> dict:
    emit_stage("counsel")
    if state.get("route") and state["route"].intent != "concept_question" and state.get("saju") is None:
        return {"answer": NO_READING_REPLY, "answer_model": "rule"}

    saju = state.get("saju")
    prompt_text = build_prompt(
        hist=state.get("history", []),
        category=state["session_category"],
        user_msg=state["user_message"],
        saju_summary=saju.summary if saju else "",
    )
    try:
        out = chat_complete(prompt_text)
    except Exception:
        logger.exception("counselor: chat_complete failed")
        return {"answer": FALLBACK_REPLY, "answer_model": "fallback"}
    return {
        "answer": (out.get("content") or "").strip() or FALLBACK_REPLY,
        "answer_model": out.get("model") or "",
    }
