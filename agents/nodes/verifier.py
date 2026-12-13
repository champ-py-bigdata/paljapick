"""⑤ Verifier (코드) — 답변 문장을 사주 사실·위험 표현 규칙으로 검사한다 (agents/verify_rules.py).

스트리밍 경로(v2 SSE): Counselor가 문장마다 같은 규칙으로 이미 고쳤다 (agents/nodes/counselor.py). 이 노드는 재작성을
요청하지 않고, 인용 누락만 로그로 남긴다. 진행 단계도 내보내지 않는다 (답변이 이미 화면에 다 나온 뒤라).

비스트리밍 경로(/messages):
1. 위반이 있으면 Counselor에 지적 사항을 주고 **한 번** 다시 쓰게 한다.
2. 다시 쓴 답변에도 위반이 남으면 엔진 값으로 고치고, 고칠 수 없는 문장은 뺀 뒤 내보낸다. 이 기록이 `fixes`다.
근거가 있는데 명리 용어를 쓰면서 인용이 없으면 로그만 남긴다.
"""

import logging

from agents.nodes._stage import emit_stage
from agents.state import ConsultState, Fix, Verdict
from agents.verify_rules import apply_fixes, check_facts, check_safety, missing_citation

logger = logging.getLogger(__name__)

MAX_REWRITES = 1
UNCHECKED_MODELS = {"rule", "fallback", "guardrail"}  # 정해진 문구는 검사하지 않는다
EMPTY_AFTER_FIX = "이 질문은 지금 정확하게 답하기 어려워요. 조금 다르게 물어봐 주시겠어요?"


def verifier(state: ConsultState) -> dict:
    answer = state.get("answer") or ""
    if state.get("streaming"):
        if missing_citation(answer, len(state.get("evidence") or [])):
            logger.info("verifier: 명리 용어가 있는데 근거 인용이 없음 (session=%s)", state.get("session_id"))
        return {"verdict": Verdict(passed=True)}
    emit_stage("verify")
    if not answer or (state.get("answer_model") or "") in UNCHECKED_MODELS:
        return {"verdict": Verdict(passed=True)}

    violations = check_facts(
        answer, state.get("saju"), state.get("luck"), state.get("caveats")
    ) + check_safety(answer)
    if missing_citation(answer, len(state.get("evidence") or [])):
        logger.info("verifier: 명리 용어가 있는데 근거 인용이 없음 (session=%s)", state.get("session_id"))
    if not violations:
        return {"verdict": Verdict(passed=True)}

    reasons = [f"{v.reason}: {v.sentence}" for v in violations]
    if state.get("rewrites", 0) < MAX_REWRITES:
        return {"verdict": Verdict(passed=False, reasons=reasons)}

    fixed = apply_fixes(answer, violations) or EMPTY_AFTER_FIX
    logger.warning("verifier: 재작성 후에도 위반 %d건 → 교정·삭제", len(violations))
    return {
        "answer": fixed,
        "verdict": Verdict(passed=True, reasons=reasons),
        "fixes": [Fix(kind=v.kind, before=v.sentence, after=v.after) for v in violations],
    }


def next_after_verifier(state: ConsultState) -> str:
    """비스트리밍 경로에서 검사에 실패하면 Counselor 재작성 (최대 1회)."""
    verdict = state.get("verdict")
    if verdict and not verdict.passed and state.get("rewrites", 0) < MAX_REWRITES:
        return "rewrite"
    return "end"


def mark_rewrite(state: ConsultState) -> dict:
    return {"rewrites": state.get("rewrites", 0) + 1}
