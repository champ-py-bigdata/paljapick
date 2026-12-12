"""④ Counselor — 카테고리별 프롬프트(agents/prompts/counselor/*.yaml) + 사주 사실 + 근거로 답변을 쓴다.

- 공통 규칙(_base.yaml) 뒤에 카테고리 관점을 붙인다. Router가 카테고리를 2~3개 고르면 관점을 순서대로 이어 붙여
  한 번만 호출한다 (복합 질문 v1, agents.md 3장 ④).
- 답변 끝의 구분자 뒤는 추천 후속 질문으로 떼어 낸다 (스트리밍과 구조화 출력을 함께 쓰기 어려워서).
- 근거에 없는 인용 번호([7] 등)는 지운다. 근거 카드와 번호가 어긋나지 않게.
- Verifier가 재작성을 요청하면(rewrites > 0) 지적 사항을 붙여 다시 쓴다.
"""

from __future__ import annotations

import logging
import re

from agents.nodes._stage import emit_stage
from agents.prompts import load_prompt
from agents.state import ConsultState
from consult.services.llm_openai import chat_complete

logger = logging.getLogger(__name__)

FALLBACK_REPLY = "지금은 답변을 만들 수 없어요. 잠시 후 다시 시도해 주세요."
NO_READING_REPLY = (
    "상담하려면 먼저 사주를 등록해 주세요. 내 사주 등록 화면에서 생년월일과 태어난 시간을 고르면 돼요."
)
SUGGESTION_MARKER = "<<추천 질문>>"
MAX_SUGGESTIONS = 3
CITATION = re.compile(r"\[(\d{1,2})\]")
# LLM에 보내는 사주 값. 이름·생년월일·성별 같은 개인 정보는 보내지 않는다 (해석에 필요 없음)
SAJU_FIELDS_FOR_LLM = {
    "day_master", "pillars", "pillar_ten_gods", "strength", "relations", "elements", "ten_gods", "config_line",
}  # fmt: skip
CATEGORY_FILES = {"LOVE", "MONEY", "CAREER", "HEALTH", "SELF", "MIND", "FUTURE", "DECIDE", "READING"}


def build_messages(state: ConsultState) -> tuple[str, str, str]:
    """(system, user, 프롬프트 태그). 테스트와 평가에서 프롬프트를 그대로 보려고 따로 둔다."""
    base = load_prompt("counselor", "_base")
    route = state.get("route")
    categories = [c for c in ((route.categories if route else None) or []) if c in CATEGORY_FILES]
    categories = categories or [state["session_category"]]
    perspectives = [
        load_prompt("counselor", c.lower()).render("perspective") for c in dict.fromkeys(categories)
    ]

    saju = state.get("saju")
    luck = state.get("luck")
    saju_json = saju.model_dump(include=SAJU_FIELDS_FOR_LLM, exclude_none=True) if saju else None
    system = base.render(
        "system", perspectives=perspectives, risk_flags=list(route.risk_flags) if route else []
    )
    user = base.render(
        "user",
        saju=saju_json,
        luck=luck.model_dump(exclude_none=True) if luck else None,
        caveats=state.get("caveats") or [],
        evidence=state.get("evidence") or [],
        memories=state.get("memories") or [],
        history=state.get("history") or [],
        question=state["user_message"],
        time_text=route.time_ref.text if route and route.time_ref else "",
        suggestion_marker=SUGGESTION_MARKER,
    )
    verdict = state.get("verdict")
    if state.get("rewrites") and verdict and verdict.reasons:
        user += "\n\n[다시 쓰기] 이전 답변에서 고칠 점: " + "; ".join(verdict.reasons)
    return system, user, base.tag


def split_suggestions(text: str) -> tuple[str, list[str]]:
    body, _, tail = text.partition(SUGGESTION_MARKER)
    suggestions = [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip() for line in tail.splitlines()]
    return body.strip(), [s for s in suggestions if s][:MAX_SUGGESTIONS]


def drop_bad_citations(text: str, n_evidence: int) -> str:
    return CITATION.sub(lambda m: m.group(0) if 1 <= int(m.group(1)) <= n_evidence else "", text)


def counselor(state: ConsultState) -> dict:
    emit_stage("counsel")
    if state.get("route") and state["route"].intent != "concept_question" and state.get("saju") is None:
        return {"answer": NO_READING_REPLY, "answer_model": "rule", "suggestions": []}

    system, user, tag = build_messages(state)
    base = load_prompt("counselor", "_base")
    try:
        out = chat_complete(user, system=system, temperature=base.temperature, max_tokens=base.max_tokens)
    except Exception:
        logger.exception("counselor: chat_complete failed")
        return {"answer": FALLBACK_REPLY, "answer_model": "fallback", "suggestions": []}

    body, suggestions = split_suggestions(out.get("content") or "")
    body = drop_bad_citations(body, len(state.get("evidence") or []))
    return {
        "answer": body or FALLBACK_REPLY,
        "answer_model": f"{out.get('model') or ''} {tag}".strip(),
        "suggestions": suggestions,
    }
