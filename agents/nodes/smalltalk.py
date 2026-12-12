"""④s Smalltalk — 인사·감사에 소형 LLM으로 1~2문장. 검색·사주 계산·사실 검사를 거치지 않는다.

LLM을 쓸 수 없거나(CONSULT_MOCK=1) 실패하면 고정 답변을 쓴다.
"""

import logging

from agents.prompts import load_prompt
from agents.state import ConsultState
from consult.services.llm_openai import chat_complete, llm_enabled, model_for
from core.categories import CATEGORIES

logger = logging.getLogger(__name__)

SMALLTALK_REPLY = "반가워요! 고민되는 일이 있으면 편하게 물어보세요. 사주를 근거로 함께 살펴볼게요."
CATEGORY_LABELS = {key: label for key, label, *_ in CATEGORIES}
MAX_CHARS = 200


def smalltalk(state: ConsultState) -> dict:
    if not llm_enabled():
        return {"answer": SMALLTALK_REPLY, "answer_model": "rule", "suggestions": []}
    prompt = load_prompt("smalltalk", "reply")
    context = {
        "category_label": CATEGORY_LABELS.get(state["session_category"], ""),
        "message": state["user_message"],
    }
    try:
        out = chat_complete(
            prompt.render("user", **context),
            system=prompt.render("system", **context),
            model=model_for(prompt.model_tier),
            temperature=prompt.temperature,
            max_tokens=prompt.max_tokens,
        )
    except Exception:
        logger.exception("smalltalk: LLM failed")
        return {"answer": SMALLTALK_REPLY, "answer_model": "rule", "suggestions": []}
    text = (out.get("content") or "").strip()[:MAX_CHARS] or SMALLTALK_REPLY
    return {
        "answer": text,
        "answer_model": f"{out.get('model') or ''} {prompt.tag}".strip(),
        "suggestions": [],
    }
